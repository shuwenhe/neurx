"""Qwen3.6 HF config + manifest validation through native S compilation."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
S_ROOT = Path(os.environ.get('S_REPO_ROOT', ROOT.parent / 's'))
COMPILER = Path(os.environ.get('S_NATIVE_COMPILER', S_ROOT / 'bin/s_compiler'))
MODEL_DIR = ROOT.parent / 'model' / 'Qwen3.6-35B-A3B'


def _write_qwen3_config(path: Path, layers: int = 1) -> None:
    layer_types = ["linear_attention"] * layers
    path.write_text(json.dumps({
        "model_type": "qwen3_5_moe",
        "architectures": ["Qwen3_5MoeForConditionalGeneration"],
        "text_config": {
            "model_type": "qwen3_5_moe_text",
            "hidden_size": 8,
            "vocab_size": 32,
            "num_hidden_layers": layers,
            "layer_types": layer_types,
            "num_attention_heads": 2,
            "num_key_value_heads": 1,
            "head_dim": 4,
            "attention_bias": False,
            "attention_dropout": 0.0,
            "attn_output_gate": True,
            "hidden_act": "silu",
            "tie_word_embeddings": False,
            "rms_norm_eps": 1e-6,
            "dtype": "bfloat16",
            "max_position_embeddings": 128,
            "linear_num_key_heads": 1,
            "linear_num_value_heads": 2,
            "linear_key_head_dim": 2,
            "linear_value_head_dim": 2,
            "linear_conv_kernel_dim": 4,
            "mamba_ssm_dtype": "float32",
            "num_experts": 4,
            "num_experts_per_tok": 2,
            "moe_intermediate_size": 8,
            "shared_expert_intermediate_size": 8,
            "partial_rotary_factor": 0.5,
            "rope_parameters": {
                "rope_type": "default",
                "rope_theta": 10000.0,
                "partial_rotary_factor": 0.5,
                "mrope_section": [1, 1, 0],
                "mrope_interleaved": True,
            },
        },
    }))


def _pack_tensor(shape, dtype="BF16"):
    elements = 1
    for dim in shape:
        elements *= dim
    if dtype == "BF16":
        payload = b"\x80\x3f" * elements
    elif dtype == "F32":
        payload = b"\x00\x00\x80\x3f" * elements
    else:
        raise ValueError(dtype)
    return payload


def _write_safetensors(path: Path, tensors: dict) -> None:
    header = {}
    data = bytearray()
    for name, (shape, dtype) in tensors.items():
        payload = _pack_tensor(shape, dtype)
        begin = len(data)
        data.extend(payload)
        header[name] = {"dtype": dtype, "shape": shape, "data_offsets": [begin, len(data)]}
    encoded = json.dumps(header, separators=(",", ":")).encode("utf-8")
    path.write_bytes(struct.pack("<Q", len(encoded)) + encoded + data)


def _minimal_qwen3_tensors(layers: int = 1) -> dict:
    tensors = {
        "model.language_model.embed_tokens.weight": ([32, 8], "BF16"),
        "model.language_model.norm.weight": ([8], "BF16"),
        "lm_head.weight": ([32, 8], "BF16"),
    }
    for layer in range(layers):
        prefix = f"model.language_model.layers.{layer}."
        tensors[prefix + "input_layernorm.weight"] = ([8], "BF16")
        tensors[prefix + "post_attention_layernorm.weight"] = ([8], "BF16")
        tensors[prefix + "mlp.gate.weight"] = ([4, 8], "BF16")
    return tensors


class NativeQwen35ConfigManifest(unittest.TestCase):
    def _compile_and_run(self, body: str, extra_sources: list[str]):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-config-manifest-') as temporary:
            folder = Path(temporary)
            source = folder / 'probe.s'
            source.write_text(
                'package main\n'
                'import ("neurx.models.formats.hf_config"; "neurx.inference.runtime.model_manifest")\n'
                'func main() int {\n' + body + '\nreturn 0\n}\n'
            )
            assembly = folder / 'probe.sasm'
            executable = folder / 'probe'
            result = subprocess.run(
                [str(COMPILER), '--compile-unit', str(assembly), *extra_sources, str(source)],
                capture_output=True,
                text=True,
                timeout=240,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(COMPILER), '--emit-bin', str(assembly), str(executable)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return subprocess.run([str(executable)], capture_output=True, text=True, timeout=120)

    def _run_hf(self, body: str):
        return self._compile_and_run(body, [str(ROOT / 'src/model/formats/hf_config.s')])

    def _run_manifest(self, body: str):
        return self._compile_and_run(body, [
            str(ROOT / 'src/model/formats/hf_config.s'),
            str(ROOT / 'src/inference/runtime/model_manifest.s'),
        ])

    def test_qwen35_nested_text_config_is_parsed(self):
        self.assertTrue(MODEL_DIR.is_dir(), f'model not found: {MODEL_DIR}')
        result = self._run_hf(f'''
hf_model_config c = load_hf_config("{MODEL_DIR}")
if !c.valid {{ return 1 }}
if c.hidden_size != 2048 || c.layers != 40 || c.attention_heads != 16 || c.kv_heads != 2 {{ return 2 }}
if c.vocabulary_size != 248320 || c.max_position_embeddings != 262144 {{ return 3 }}
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_qwen35_missing_text_config_fails(self):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-missing-text-') as temporary:
            model = Path(temporary)
            (model / 'config.json').write_text(json.dumps({"model_type": "qwen3_5_moe"}))
            result = self._run_hf(f'''
hf_model_config c = load_hf_config("{model}")
if c.valid {{ return 1 }}
if c.error_code != "missing_text_config" {{ return 2 }}
''')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_real_qwen35_manifest_validates_26_shards(self):
        self.assertTrue(MODEL_DIR.is_dir(), f'model not found: {MODEL_DIR}')
        result = self._run_manifest(f'''
hf_model_manifest m = neurx.inference.runtime.model_manifest.load_hf_model_manifest("{MODEL_DIR}")
if !m.valid {{ println(m.error_message); return 1 }}
if m.config.model_type != "qwen3_5_moe" || m.config.num_layers != 40 {{ return 2 }}
if len(m.archives) != 26 {{ return 3 }}
if m.tensor_count != 1045 {{ return 4 }}
if m.weight_bytes <= 70000000000 {{ return 5 }}
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_manifest_rejects_missing_shard(self):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-missing-shard-') as temporary:
            model = Path(temporary)
            _write_qwen3_config(model / 'config.json')
            _write_safetensors(model / 'model-00001-of-00002.safetensors', _minimal_qwen3_tensors())
            (model / 'model.safetensors.index.json').write_text(json.dumps({
                "weight_map": {
                    "model.language_model.embed_tokens.weight": "model-00001-of-00002.safetensors",
                    "model.language_model.norm.weight": "model-00002-of-00002.safetensors",
                    "lm_head.weight": "model-00002-of-00002.safetensors",
                    "model.language_model.layers.0.input_layernorm.weight": "model-00001-of-00002.safetensors",
                    "model.language_model.layers.0.post_attention_layernorm.weight": "model-00001-of-00002.safetensors",
                    "model.language_model.layers.0.mlp.gate.weight": "model-00001-of-00002.safetensors",
                }
            }))
            result = self._run_manifest(f'''
hf_model_manifest m = neurx.inference.runtime.model_manifest.load_hf_model_manifest("{model}")
if m.valid {{ return 1 }}
println(m.error_message)
''')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("model-00002-of-00002.safetensors", result.stdout)

    def test_manifest_rejects_indexed_tensor_missing_from_shards(self):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-index-missing-tensor-') as temporary:
            model = Path(temporary)
            _write_qwen3_config(model / 'config.json')
            _write_safetensors(model / 'model-00001-of-00001.safetensors', _minimal_qwen3_tensors())
            mapping = {name: "model-00001-of-00001.safetensors" for name in _minimal_qwen3_tensors().keys()}
            mapping["model.language_model.layers.0.fake_tensor.weight"] = "model-00001-of-00001.safetensors"
            (model / 'model.safetensors.index.json').write_text(json.dumps({"weight_map": mapping}))
            result = self._run_manifest(f'''
hf_model_manifest m = neurx.inference.runtime.model_manifest.load_hf_model_manifest("{model}")
if m.valid {{ return 1 }}
println(m.error_message)
''')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("indexed tensor is missing from shards", result.stdout)

    def test_manifest_rejects_tensor_missing_from_index(self):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-unindexed-tensor-') as temporary:
            model = Path(temporary)
            _write_qwen3_config(model / 'config.json')
            tensors = _minimal_qwen3_tensors()
            tensors["model.language_model.layers.0.extra_tensor.weight"] = ([2, 2], "BF16")
            _write_safetensors(model / 'model-00001-of-00001.safetensors', tensors)
            mapping = {name: "model-00001-of-00001.safetensors" for name in _minimal_qwen3_tensors().keys()}
            (model / 'model.safetensors.index.json').write_text(json.dumps({"weight_map": mapping}))
            result = self._run_manifest(f'''
hf_model_manifest m = neurx.inference.runtime.model_manifest.load_hf_model_manifest("{model}")
if m.valid {{ return 1 }}
println(m.error_message)
''')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("missing from index", result.stdout)

    def test_manifest_rejects_invalid_offsets(self):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-invalid-offsets-') as temporary:
            model = Path(temporary)
            _write_qwen3_config(model / 'config.json')
            header = {
                "model.language_model.embed_tokens.weight": {"dtype": "BF16", "shape": [32, 8], "data_offsets": [0, 513]},
                "model.language_model.norm.weight": {"dtype": "BF16", "shape": [8], "data_offsets": [513, 529]},
                "lm_head.weight": {"dtype": "BF16", "shape": [32, 8], "data_offsets": [529, 1041]},
                "model.language_model.layers.0.input_layernorm.weight": {"dtype": "BF16", "shape": [8], "data_offsets": [1041, 1057]},
                "model.language_model.layers.0.post_attention_layernorm.weight": {"dtype": "BF16", "shape": [8], "data_offsets": [1057, 1073]},
                "model.language_model.layers.0.mlp.gate.weight": {"dtype": "BF16", "shape": [4, 8], "data_offsets": [1073, 1137]},
            }
            encoded = json.dumps(header, separators=(",", ":")).encode("utf-8")
            (model / 'model.safetensors').write_bytes(struct.pack("<Q", len(encoded)) + encoded + b"\x00" * 1137)
            result = self._run_manifest(f'''
hf_model_manifest m = neurx.inference.runtime.model_manifest.load_hf_model_manifest("{model}")
if m.valid {{ return 1 }}
println(m.error_message)
''')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("invalid tensor metadata", result.stdout)

    def test_manifest_rejects_malformed_or_empty_index(self):
        with tempfile.TemporaryDirectory(prefix='neurx-qwen35-bad-index-') as temporary:
            model = Path(temporary)
            _write_qwen3_config(model / 'config.json')
            _write_safetensors(model / 'model-00001-of-00001.safetensors', _minimal_qwen3_tensors())
            (model / 'model.safetensors.index.json').write_text('{"weight_map":')
            result = self._run_manifest(f'''
hf_model_manifest m = neurx.inference.runtime.model_manifest.load_hf_model_manifest("{model}")
if m.valid {{ return 1 }}
println(m.error_message)
''')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotEqual(result.stdout.strip(), "")


if __name__ == '__main__':
    unittest.main()
