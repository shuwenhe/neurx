"""Compare native two-token activations against checkpoint-backed Transformers BF16."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path

import numpy as np
from qwen35_official_reference import configure_runtime
from safetensors import safe_open
import torch
from torch.nn import functional as F
from transformers.models.qwen3_5_moe.configuration_qwen3_5_moe import Qwen3_5MoeConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import (
    Qwen3_5MoeDecoderLayer,
    Qwen3_5MoeRMSNorm,
    Qwen3_5MoeTextRotaryEmbedding,
)


def metrics(actual, expected):
    actual = actual.reshape(-1).astype(np.float64)
    expected = expected.reshape(-1).astype(np.float64)
    finite = np.isfinite(actual) & np.isfinite(expected)
    a, b = actual[finite], expected[finite]
    delta = np.abs(a - b)
    return dict(
        max_abs=float(delta.max()),
        max_relative=float((delta / np.maximum(np.abs(b), 1e-6)).max()),
        mean_abs=float(delta.mean()),
        relative_l2=float(np.linalg.norm(delta) / max(np.linalg.norm(b), 1e-6)),
        nonfinite=int((~finite).sum()),
    )


@torch.inference_mode()
def compare(path, trace_path, layer_trace_path=None):
    config = Qwen3_5MoeConfig.from_pretrained(path).text_config
    config._attn_implementation = "eager"
    config._experts_implementation = "eager"
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    runtime = configure_runtime(memory_fraction=.35)
    index = json.loads((path / "model.safetensors.index.json").read_text())["weight_map"]
    prefix = "model.language_model."
    hidden = config.hidden_size
    layers = config.num_hidden_layers
    native = np.fromfile(trace_path, dtype=np.float32)
    assert native.size == layers * 2 * hidden + config.vocab_size
    activations = native[: layers * 2 * hidden].reshape(layers, 1, 2, hidden)
    results = []
    stage_traces = {}
    if layer_trace_path is not None:
        indices = (0, config.layer_types.index("full_attention"), layers - 1)
        data = np.fromfile(layer_trace_path, dtype=np.float32).reshape(len(indices), 6, 1, 2, hidden)
        stage_traces = dict(zip(indices, data))

    with ExitStack() as files:
        shards = {
            shard: files.enter_context(safe_open(path / shard, framework="pt"))
            for shard in set(index.values())
        }

        def tensor(name):
            return shards[index[name]].get_tensor(name)

        name = prefix + "embed_tokens.weight"
        embedding = shards[index[name]].get_slice(name)[42:44].cuda().unsqueeze(0)
        current = embedding
        positions = torch.arange(2, device="cuda").view(1, 1, 2).expand(3, 1, 2)
        rope = Qwen3_5MoeTextRotaryEmbedding(config).cuda()(embedding, positions)
        mask = torch.zeros((1, 1, 2, 2), device="cuda", dtype=torch.bfloat16)
        mask[0, 0, 0, 1] = torch.finfo(mask.dtype).min

        for i, kind in enumerate(config.layer_types):
            with torch.device("meta"):
                layer = Qwen3_5MoeDecoderLayer(config, i)
            state = {key: tensor(f"{prefix}layers.{i}.{key}").cuda() for key in layer.state_dict()}
            layer.load_state_dict(state, assign=True)
            layer.eval()
            layer_mask = mask if kind == "full_attention" else None
            current = layer(current, rope, attention_mask=layer_mask)
            previous = embedding if i == 0 else torch.from_numpy(activations[i - 1]).cuda().bfloat16()
            local = layer(previous, rope, attention_mask=layer_mask)
            results.append(dict(
                layer=i, kind=kind,
                end_to_end=metrics(activations[i], current.float().cpu().numpy()),
                local=metrics(activations[i], local.float().cpu().numpy()),
            ))
            if i in stage_traces:
                native_stages = stage_traces[i]
                native_stage = [torch.from_numpy(stage).cuda() for stage in native_stages]
                mixer_input = native_stage[0].bfloat16()
                mixer = (layer.linear_attn(mixer_input) if kind == "linear_attention"
                         else layer.self_attn(mixer_input, rope, mask)[0])
                moe_input = native_stage[3].bfloat16().reshape(-1, hidden)
                router_logits, _, official_ids = layer.mlp.gate(moe_input)
                stable_ids = torch.argsort(router_logits, dim=-1, descending=True, stable=True)
                count = config.num_experts_per_tok
                stable_top = stable_ids[:, :count]
                ordered_logits = router_logits.gather(-1, stable_ids)
                results[-1].update(stages={
                    key: metrics(actual, expected.float().cpu().numpy())
                    for key, actual, expected in (
                        ("mixer_norm", native_stages[0], layer.input_layernorm(previous)),
                        ("mixer", native_stages[1], mixer),
                        ("moe_norm", native_stages[3], layer.post_attention_layernorm(native_stage[2].bfloat16())),
                        ("moe", native_stages[4], layer.mlp(moe_input.view(1, 2, hidden))),
                    )
                }, official_expert_ids=official_ids.tolist(), stable_expert_ids=stable_top.tolist(),
                   router_boundary_tie=(ordered_logits[:, count - 1] == ordered_logits[:, count]).tolist())
                del mixer, native_stage
            del layer, state, local
        norm = Qwen3_5MoeRMSNorm(hidden, config.rms_norm_eps).cuda().bfloat16()
        norm.load_state_dict({"weight": tensor(prefix + "norm.weight")})
        lm_head = tensor("lm_head.weight").cuda()
        expected = F.linear(norm(current[:, -1]), lm_head).float().cpu().numpy()[0]
        native_last = torch.from_numpy(activations[-1, :, -1]).cuda().bfloat16()
        local_head = F.linear(norm(native_last), lm_head).float().cpu().numpy()[0]
        actual = native[-config.vocab_size:]
        return dict(runtime=runtime, layers=results, logits=metrics(actual, expected), lm_head_local=metrics(actual, local_head),
                    native_argmax=int(actual.argmax()), reference_argmax=int(expected.argmax()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("native_trace", type=Path)
    parser.add_argument("--layer-trace", type=Path)
    args = parser.parse_args()
    report = compare(args.checkpoint, args.native_trace, args.layer_trace)
    print(json.dumps(report, indent=2))
    # A top-1 mismatch or any nonfinite value fails the minimum parity gate.
    finite = report["logits"]["nonfinite"] == 0 and all(
        row["end_to_end"]["nonfinite"] == 0 for row in report["layers"]
    )
    raise SystemExit(0 if finite and report["native_argmax"] == report["reference_argmax"] else 1)
