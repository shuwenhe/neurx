# GPU Performance Benchmark — GLM-4.7

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

## Status: BLOCKED (GPU inference not executed; CPU baseline recorded for comparison)

---

## CPU Baseline (Reference Only)

Measured on the same hardware during P0.6. Not used as the GPU acceptance result.

| Metric | Baseline (P0.6) | Optimized (P0.6 AVX2) |
|---|---|---|
| Binary | `/tmp/neurx_glm47_p06_baseline` | `/tmp/neurx_glm47_p06_optimized` |
| Binary SHA-256 | `40f99e0a...` | `6f1b5525...` |
| Model loading | ~160 ms | ~100 ms |
| Tokenization | ~1.2 ms | ~1.2 ms |
| Prefill (21 tokens) | ~108 s | ~71 s |
| Decode throughput | 0.197 tokens/s | 0.307 tokens/s |
| Decode latency | ~5,177 ms/token | ~3,310 ms/token |
| Peak RSS | ~12.0 GiB | ~12.2 GiB |
| CPU utilization | 99% | 99% |

Probe run (8-token, quick): `wall=44.83s, decode ~3,400 ms/token ≈ 0.30 tokens/s`.

---

## GPU Performance Targets (Design Goals, Not Measured)

These are design targets for when a ≥ 24 GiB GPU is available. No benchmark data exists.

| Metric | CPU (measured) | GPU target | Basis |
|---|---|---|---|
| Model loading | ~100–160 ms | 5–15 s | HBM3e bandwidth vs PCIe upload |
| Weight upload to VRAM | N/A (mmap) | 15–30 s | PCIe Gen4 ×16 = 32 GB/s, 17 GiB upload |
| Prefill 21-token | ~71 s | 0.1–1 s | GPU TFLOPS vs CPU |
| TTFT | ~71 s | 0.1–1 s | Same as prefill |
| Decode throughput | 0.307 tokens/s | 10–50 tokens/s | Estimated 30–150× GPU speedup |
| Decode latency | 3,310 ms/token | 20–100 ms/token | Estimated |
| Peak VRAM | N/A | ~17.4 GiB | Weights + KV + workspace |
| GPU utilization | N/A | TBD | Depends on memory-bound vs compute |

**Actual GPU measurements will replace these targets when hardware is available.**
Targets are estimates only; no speedup claim is made.

---

## GPU Benchmarking Plan (For Future Execution)

When a suitable GPU is available:

```bash
# 1. Compile GPU inference binary
nvcc -std=c++17 -O3 -arch=sm_89 \          # or sm_90 for H100
  -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT \
  tests/glm47_gpu/glm47_cuda_inference.cu \
  src/runtime/model/glm47/gguf_reader.cpp \
  src/runtime/model/glm47/tokenizer.cpp \
  src/runtime/model/glm47/chat_template.cpp \
  src/runtime/model/glm47/sampling.cpp \
  -lcublas -o /tmp/neurx_glm47_gpu

# 2. Run with time measurement
/usr/bin/time -v \
  /tmp/neurx_glm47_gpu \
  /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf \
  '你好，请用中文介绍 GLM-4.7 的模型架构，并解释 Transformer、MoE、MLA 和 KV Cache 的工作原理。' \
  32

# 3. Collect GPU utilization
nvidia-smi dmon -s u -d 1 &   # GPU util every second
# ... run inference ...
kill $!

# 4. Measure per-kernel time
nvprof --print-gpu-trace /tmp/neurx_glm47_gpu ...
# or
ncu --metrics sm__throughput.avg.pct_of_peak_sustained_elapsed ...
```

Metrics to record:
- Initialization time (gguf_reader + mmap)
- VRAM upload time (host→device weight transfer)
- Per-token prefill kernel time
- Per-token decode kernel time (Q4K + Q6K matmul separately)
- AllReduce if multi-GPU
- Peak `nvidia-smi` VRAM usage

---

## Status Summary

| Benchmark | Status |
|---|---|
| CPU baseline | PASS (from P0.6) |
| GPU model loading time | BLOCKED |
| GPU weight transfer time | BLOCKED |
| GPU prefill time | BLOCKED |
| GPU TTFT | BLOCKED |
| GPU decode tokens/s | BLOCKED |
| GPU utilization | BLOCKED |
| Peak VRAM | BLOCKED |
| GPU vs CPU comparison | BLOCKED |
