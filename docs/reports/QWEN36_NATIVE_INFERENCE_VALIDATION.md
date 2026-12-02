# Qwen3.6-35B-A3B native text inference validation

## Repository and environment

- Repository `/app/shuwen/neurx`, branch `main`, starting HEAD `8636944c323da8f7da33e1c15501be2464e49903`. The working tree was clean when the audit began. No branch switch or commit.
- Checkpoint `/app/shuwen/model/Qwen3.6-35B-A3B` declares `Qwen3_5MoeForConditionalGeneration` and `qwen3_5_moe`. The index lists 1,045 tensors across 26 shards with 71,903,645,408 bytes of tensor payload. Native binding validates the text shapes and shard offsets. The vision and MTP tensors are excluded by the existing manifest.
- The checkpoint declares hidden size 2,048, vocabulary size 248,320, 30 DeltaNet layers, 10 Full Attention layers, and 8 selected experts out of 256 per layer. The tokenizer uses byte-level BPE. Generation metadata lists EOS IDs 248046 and 248044.
- NVIDIA RTX 4060 Ti with 16,380 MiB, driver 580.159.03, CUDA compiler 12.0.140, and 31 GiB system RAM. The isolated reference environment provides PyTorch 2.6.0+cu124 and Transformers 5.15.0.

## Component audit and test gates

| Component | Existing implementation inspected | Current evidence | Integration |
| --- | --- | --- | --- |
| Config, registry and manifest | `hybrid_config.cpp`, `architecture_registry.cpp` | PASS for actual checkpoint binding, including 693 executed text tensors | Construct sessions from config layer kinds and validated tensor names |
| BF16 representation, shard views and bounded reads | `mapped_weight_store.cpp`, `qwen35_checkpoint_binding.cpp`, `qwen35_weight_reader.cpp` | PASS for real binding and slice lifetime tests | Read BF16 expert tiles on demand and stage the BF16 LM head by rows |
| Offset RMSNorm and residuals | Layer norm and residual kernels in `hybrid_decoder_layer.cu` and `hybrid_moe_layer.cu` | PASS for native two-token consistency. The independent BF16 run records nonzero numerical differences | Convert checkpoint offset weights to multiplicative scales and round layer boundaries |
| DeltaNet, convolution history and recurrent state | `hybrid_deltanet_bf16.cu`, `hybrid_mixer_state.h` | PASS for real layer 0 execution and internal prefill/decode consistency | Reuse the BF16 state session and suppress diagnostic snapshots in normal forwards |
| Gated Full Attention, partial RoPE and KV cache | `hybrid_attention_cuda.cu`, `gated_attention_kernels.cuh` | PASS for real layer 3 execution and internal prefill/decode consistency | Add BF16 activation rounding to the existing attention kernels |
| MoE router, Top-K, routed and shared experts | `hybrid_moe_bf16.cu`, `hybrid_moe_layer.cu` | PASS for execution on actual checkpoint layers. The independent BF16 run records nonzero numerical differences | Bind expert slices per layer, add intermediate rounding and preserve bounded per-expert uploads |
| Token IDs, complete CUDA stack and logits | `hybrid_complete_stack.cu`, `bpe_tokenizer.cpp`, checkpoint embedding/norm/LM head leases | PASS for actual 40-layer prefill and decode, logits shape and finite outputs | `Qwen35ModelSession` connects embeddings, persistent layer state, final norm and LM head |
| Formal launch and generation | `makefile`, `scripts/check_inference_model.py`, existing chat entry | PASS for preflight, native CUDA execution and 32 generated tokens | Dispatch this architecture to the C++/CUDA chat entry after native manifest and tokenizer preflight |
| Independent BF16 parity | `qwen36_real_model_reference.py` and the checkpoint-backed official Torch decoder layer | PASS for the two-token top-1 and finite-value gate. Wider parity remains unverified | Compare layer outputs and local sublayer inputs to isolate the discrepancies |
| Memory and initialization safety | Repo Compute Sanitizer wrapper | PASS for real checkpoint prefill and decode under memcheck and initcheck | Instrument actual checkpoint prefill and decode |

The missing production interfaces were a checkpoint-to-layer constructor, a token-to-logits session owning KV and recurrent state, and an architecture-specific native launch after preflight. They are now implemented by `bind_qwen35_layer`, `Qwen35ModelSession`, and the Qwen CUDA chat entry. Existing dense and other MoE models keep their previous `chat-gpu` path.

The dependency order was config and manifest → bounded BF16 binding → real DeltaNet and Full Attention complete layers → 40-layer stack and LM head → multi-token prefill and continued decode → native tokenizer, EOS and CLI → formal 32-token run. The gates use real checkpoint probes, native prefill versus decode consistency, independent BF16 reference traces, and CUDA memory and initialization checks.

## Reproduction

From the repository root, send a prompt long enough to avoid immediate EOS.

```bash
printf '%s\n' 'Write a detailed explanation of how a seed grows into a tree, in five complete sentences.' |
  make inference CHAT_MODEL_PATH=/app/shuwen/model/Qwen3.6-35B-A3B
```

The chat executable uses one independent text prompt per input line, greedy selection, a 2,048-token context, and the checkpoint EOS IDs. The host reads one expert at a time. CUDA keeps mixer, router, shared weights, one expert upload slot per layer, recurrent and KV state, and the BF16 LM head. The runtime checks an explicit device budget and available device headroom.

```bash
make artifact/build/qwen35_native/real_layer_probe artifact/build/qwen35_native/real_model_probe
model=/app/shuwen/model/Qwen3.6-35B-A3B
out=artifact/build/qwen35_native/validation
mkdir -p "$out"
artifact/build/qwen35_native/real_layer_probe "$model"
artifact/build/qwen35_native/real_model_probe "$model" "$out/trace.bin"
artifact/build/qwen35_native/real_layer_probe "$model" "$out/trace.bin" "$out/layer_trace.bin"
artifact/reference-env/bin/python test/native-construction/qwen36_real_model_reference.py \
  "$model" "$out/trace.bin" --layer-trace "$out/layer_trace.bin" > "$out/reference.json"
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- artifact/build/qwen35_native/real_model_probe "$model"
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- artifact/build/qwen35_native/real_model_probe "$model"
```

## Measured 32-token run

The formal entry point exited 0 with a 30-token prompt and 32 generated tokens. Sampling used the native greedy selector. Torch was used only by the separate validation program.

| Metric | Measured value |
| --- | ---: |
| Checkpoint metadata load and validation | 0.00612 s |
| Weight binding and GPU initialization | 5.182 s |
| Prefill | 42.446 s |
| TTFT after initialization and tokenization | 42.448 s |
| Decode, 31 steps | 28.067 s |
| TPOT | 0.905 s |
| Decode throughput | 1.105 token/s |
| Peak host RSS | 359,400 KiB |
| Tracked device allocation | 4,963,613,472 bytes |
| Peak sampled device-wide VRAM | 5,323 MiB |
| Sampled GPU utilization | 29.24% mean, 84% peak |

The device-wide baseline was 461 MiB. Utilization and memory were sampled every 200 ms in 385 samples. The timings are for a single run with the prevailing page cache. The run logs are under `artifact/build/qwen35_native/final_acceptance/`.

The generated prefix was:

> The process begins when a seed absorbs water, triggering the activation of enzymes that break down stored nutrients to fuel initial growth. As the embryo inside the seed swells

## Changes and diagnostics

- `qwen35_real_layer.cu` binds validated checkpoint tensors to the existing mixer and MoE sessions. Expert upload uses raw BF16 slices. Wrapper and MoE workspace allocations are included in admission.
- `qwen35_model_session.cu` owns the native stack, output head, initialization and generation state. Invalid inputs are rejected before changing layer state. After an execution failure, reset is required.
- `qwen35_chat.cpp`, `bpe_tokenizer.*`, `check_inference_model.py` and `makefile` implement Qwen-specific tokenizer validation, preflight routing, native text generation and profiling.
- The real checkpoint probes under `test/native-construction/` cover both mixer types, real binding, logits, reset, context rejection, budget admission and prefill across a chunk boundary. Per-layer reference metrics and selected intermediate comparisons are in `artifact/build/qwen35_native/validation/reference.json`. Maximum relative error uses a denominator floor of `1e-6`.


## Independent BF16 result and sanitizer status

The final reference run used the repository’s fixed PyTorch CUDA settings with TF32 and BF16 reduced-precision reduction disabled. Before applying those settings, the two-token test produced different top-1 IDs. With the fixed configuration, the reference passed the finite-value and top-1 checks with token ID 20 on both paths for input IDs 42 and 43.

| Full-vocabulary logits metric | Measured value |
| --- | ---: |
| Maximum absolute error | 0.15625 |
| Maximum relative error with floor | 303.54545 |
| Mean absolute error | 0.0272510 |
| Relative L2 | 0.00921397 |
| NaN count | 0 |
| Inf count | 0 |

The largest end-to-end hidden-state relative L2 was 0.0211024 at layer 4. The largest layer-local relative L2 was 0.0243537 at layer 36. Feeding the same native final hidden state through both output heads yielded relative L2 0.0000345942. The JSON report contains results for all 40 layers and selected intermediate activations. Wider numerical parity and bitwise equivalence remain unverified.

Both CUDA memcheck and initcheck ran on the complete real checkpoint session, exercised prefill, repeated decode, reset, chunk boundaries, and rejection cases, and returned zero errors. The model session probe tracked 4,756,934,432 device bytes at context 64 and chunk size 2. The tokenizer/preflight, configuration and checkpoint-binding regression returned 20 passing tests.

A separate Chinese prompt run exercised `NEURX_CHAT_MODEL_PATH` selection and an explicit `CHAT_MAX_NEW_TOKENS=8`. The formal entry point passed preflight, exited 0, and generated 8 tokens beginning with “太阳光由多种颜色的光组成，”.

The final regression evidence covers 20 config, checkpoint and preflight tests, 59 legacy hybrid layer and stack tests, and 16 pinned PyTorch MoE and DeltaNet tests. The mixed-stack memory assertions compare repeated identical layer patterns so they include the distinct Full Attention and DeltaNet allocations. The Phase B and D suites passed 22 tests on the isolated rerun. Numerical tolerances were preserved.
