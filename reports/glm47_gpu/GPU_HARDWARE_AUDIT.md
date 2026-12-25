# GPU Hardware Audit — GLM-4.7 Native CUDA Inference

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`
Date: 2026-12-25

---

## 1. Hardware

| Property | Value |
|---|---|
| GPU model | NVIDIA GeForce RTX 4060 Ti |
| Compute capability | 8.9 (Ada Lovelace) |
| VRAM total | 16,380 MiB (15.996 GiB) |
| VRAM free (at audit time) | 14,518 MiB (14.178 GiB) |
| VRAM used (Xorg + desktop) | 1,431 MiB |
| Driver | 580.196.07 |
| CUDA runtime | 13.0 |
| CUDA toolkit (nvcc) | 12.0.140 |
| NVLink | None |
| PCIe | Gen 4 |

## 2. CUDA Toolkit

| Component | Status |
|---|---|
| `nvcc` | `/usr/bin/nvcc` v12.0.140 |
| `cuda_runtime.h` | `/usr/include/cuda_runtime.h` |
| `cublas_v2.h` | `/usr/include/cublas_v2.h` |
| `cublasLt.h` | `/usr/include/cublasLt.h` |
| `cuda_bf16.h` | `/usr/include/cuda_bf16.h` |
| `cuda_fp16.h` | `/usr/include/cuda_fp16.h` |
| Compilation test | PASS — `nvcc -std=c++17` compiles and runs on this GPU |

## 3. Model: GLM-4.7-Flash-Q4_K_M.gguf

| Property | Value |
|---|---|
| Path | `/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf` |
| File size | 18,132,721,120 bytes (16.887 GiB) |
| GGUF version | 3 |
| Tensor count | 844 |
| KV metadata entries | 44 |
| Header + metadata | 9,475,040 bytes (9.04 MiB) |
| **Tensor data** | **18,123,246,080 bytes (16.879 GiB)** |

### Tensor type breakdown

| Type | Parameters | VRAM Required |
|---|---|---|
| Q4_K | 25.008 B | 13.101 GiB |
| Q6_K | 4.837 B | 3.695 GiB |
| Q5_0 | 0.092 B | 0.059 GiB |
| F32 | 0.006 B | 0.023 GiB |
| **TOTAL** | **29.943 B** | **16.879 GiB** |

The model uses mixed quantization: attention weights in Q4_K/Q5_0, FFN down-projections in Q6_K.

---

## 4. Memory Budget Analysis

| Item | Size | Notes |
|---|---|---|
| Quantized weights (packed, as-is) | 16.879 GiB | Cannot be reduced without re-quantization |
| KV cache (512-token context, FP16) | ~26 MiB | 47 layers × 576 × 512 × 2 bytes |
| Activation workspace | ~1 MiB | H=2048, 10 buffers |
| CUDA runtime overhead | ~300 MiB | Libraries, stack, context |
| **Total required** | **~17.21 GiB** | |
| **Available VRAM** | **14.18 GiB** | After Xorg/desktop |
| **SHORTFALL** | **~3.03 GiB** | 3,092 MiB |

**Even if all desktop GPU users were terminated** (freeing ~1.43 GiB), the available VRAM would be ~15.70 GiB — still **1.18 GiB short** of the weights alone.

---

## 5. Verdict

| Requirement | Status |
|---|---|
| GPU present and CUDA-capable | PASS |
| nvcc compilation works | PASS |
| cuBLAS/cuBLASLt available | PASS |
| Model fits in VRAM (quantized) | **BLOCKED** |
| Complete GPU inference feasible | **BLOCKED** |

### Primary Blocker

**The GLM-4.7-Flash-Q4_K_M.gguf model (16.879 GiB of quantized tensor data) cannot fit
in the available VRAM (14.178 GiB free, 15.996 GiB total) of the RTX 4060 Ti.**

No weight format conversion resolves this:
- Dequantizing to BF16 would require 29.943 B × 2 bytes ≈ **55.8 GiB** (even worse).
- Dequantizing to FP16 same as BF16.
- The quantized format is already the smallest lossless representation of these weights.

### GPU Required

| GPU | VRAM | Fits GLM-4.7-Q4KM? |
|---|---|---|
| RTX 4060 Ti (current) | 16 GiB | ❌ No (16.88 GiB needed) |
| RTX 4090 | 24 GiB | ✅ Yes |
| A10G | 24 GiB | ✅ Yes |
| A100-40G | 40 GiB | ✅ Yes |
| H100-80G | 80 GiB | ✅ Yes (comfortable) |

Minimum GPU required: **24 GiB VRAM** (RTX 4090 or equivalent).
