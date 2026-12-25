# NeurX Phase P0.6 Final Acceptance Report

## Overall status: PARTIAL — P0.6 core objectives PASS, full phase not declared COMPLETE

The native 64-token acceptance, tokenizer/template validation, reproducible CPU
profile, numerical comparison and one CPU optimization are complete and passed.
The phase is not declared COMPLETE because long-running memory/concurrency,
memory-bandwidth counters and full independent publisher-model inference parity
remain unproven.

## Acceptance criteria

| Acceptance criterion | Status |
| --- | --- |
| 64-token exact Chinese CPU acceptance | PASS |
| Complete IDs, decoded output and stopping reason | PASS |
| Repeated deterministic generation | PASS |
| Tokenizer and chat-template regression | PASS |
| Independent numerical reference comparison | PASS, scoped scalar-formula reference |
| CPU baseline benchmark | PASS |
| Major bottleneck identified with profile evidence | PASS |
| At least one independently benchmarked optimization | PASS |
| Optimized output matches correctness requirements | PASS |
| Existing targeted inference regressions | PASS |
| Memory safety regressions | PASS |
| Final source and binary fingerprints | PASS |
| Memory bandwidth metric | BLOCKED by host perf policy |
| Long-running memory stability | NOT TESTED |
| Concurrent active generation | NOT TESTED; runtime currently serializes |
| Full publisher-model inference parity | NOT TESTED |

## Measured result

- Baseline wall: 431.52–435.95 s
- Optimized wall: 280.24 s
- Baseline decode throughput: 0.1962–0.1984 tokens/s
- Optimized decode throughput: 0.3069 tokens/s
- End-to-end speedup: 1.55x
- Baseline and optimized generated the identical complete 64-token sequence.
- Both stop at `max_tokens`, not EOS.

## Changes

- Fused Q4_K dequantization + AVX2/FMA dot product.
- Runtime AVX2/FMA detection with portable scalar fallback.
- Added fused-dot numerical regression.
- Added acceptance transcript consistency checker.

Exact files:

- `src/runtime/model/glm47/q4k.cpp`
- `src/runtime/model/glm47/cpu_backend.cpp`
- `tests/glm47/q4k_test.cpp`
- `tests/glm47/check_p06_acceptance.py`

## Tests executed and actual results

PASS:

- Native 64-token greedy runs twice at baseline, all IDs/output/stop matched.
- Optimized 64-token run matched both baseline runs.
- Publisher tokenizer: 17 fixtures; full 154,820 vocabulary and 321,649 merges.
- Chat template: 14 fixtures and exact 21 prompt IDs.
- Full trace reference: all selected 47-layer checkpoints and logits within
  existing tolerances; all 253,184 values finite.
- Model, invalid input, session capacity, reset, KV lifecycle and deterministic
  repeat.
- Quantized CPU kernels, sampler and ASan/UBSan.

BLOCKED:

- `perf` hardware event counters (`perf_event_paranoid=4`).

NOT TESTED:

- multi-hour RSS drift and concurrent active requests.
- full long-context generation beyond the existing short acceptance prompt.
- arbitrary malformed UTF-8 universe.
- full external publisher inference parity across all model positions.

## Fingerprints

- Base commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`
- Optimization core patch diff SHA-256:
  `f67762065dffdeaf49ad31be06fe7dd36292e7cc4c03f7622497878b92efe11e`
- Checkpoint SHA-256:
  `a53ccc46b2a48e4b29b97f1d5828902a9d8701e74c3f7c2f5331c136b66c728b`
- Baseline binary SHA-256:
  `40f99e0adc2084e12f85137f7b9b64ada1951d6910f237bde17946c1f3e3864d`
- Optimized binary SHA-256:
  `6f1b5525672b9da78e485575449cbf0980de751b8a93ac615d49d0b07906759a`

## Reproducible commands

```bash
cmd/glm47_cpu/build.sh /tmp/neurx_glm47_p06_build
/usr/bin/time -v /tmp/neurx_glm47_p06_build \
  /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf \
  '请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。' 64
python3 tests/glm47/check_p06_acceptance.py BASELINE1 BASELINE2 PRIOR24 OPTIMIZED
```

## Remaining blocker and recommended next task

The remaining profile-dominant work is Q6_K decode/dequantization (45.7% of the
optimized profile). Implement a fused Q6_K AVX2 dot kernel using the same
runtime-dispatch and scalar-fallback pattern, then repeat the independent
reference and 64-token generation. After Q6_K, evaluate memory-bandwidth-limited
row parallelism before attempting layer-level overlap.

