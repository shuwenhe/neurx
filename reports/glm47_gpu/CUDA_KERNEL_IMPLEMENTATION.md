# CUDA Kernel Implementation — GLM-4.7 GPU Inference

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

## Status: BLOCKED — Quantized Matmul Kernels Not Implemented; GPU VRAM Insufficient

This document describes the required CUDA kernels and their implementation status.
No new GPU inference kernels were implemented in Phase D1 because:

1. The RTX 4060 Ti (16 GiB VRAM) cannot hold the model weights (16.879 GiB).
2. Per mission rules: "If complete model cannot fit, stop and report."

The kernel designs below are recorded for future implementation on a ≥24 GiB GPU.

---

## 1. Existing Reusable CUDA Infrastructure

The following NeurX CUDA components exist and are tested (Phase 5.x):

| File | Operators | Reusability for GLM-4.7 |
|---|---|---|
| `cuda_runtime_binding.cu` | malloc, free, memcpy, device count | Full — weight upload |
| `device_abi_cuda.cu` | Streams, cuBLAS, paged-attn kernel | Streams + cuBLAS |
| `hybrid_attention_cuda.cu` | RMSNorm, RoPE, GQA attention (BF16) | RMSNorm + RoPE kernels |
| `hybrid_moe_bf16.cu` | Router, expert FFN, aggregation (BF16) | Aggregation pattern reusable |
| `hf_decoder_cuda.cu` | Dense KV cache, linear layer (BF16) | KV cache pattern |
| `resource_ledger.h` | Allocation tracking | Full — all GPU allocs |
| `attention_cancellation.h` | Per-request cancellation | Full |

---

## 2. Required New CUDA Kernels

### 2.1 Q4_K Dequantize + Dot Product (Most Critical)

**Block format:** 144 bytes → 256 FP32 values

```
bytes  0-1:  d     (FP16 scale)
bytes  2-3:  dmin  (FP16 min-scale)
bytes  4-15: packed 6-bit scale/min for 8 groups (12 bytes)
bytes 16-143: 128 bytes, nibble-packed quantized values (4 bits each × 256)
```

**Kernel design (one thread per output row):**

```cuda
// Each thread computes one output element: y[row] = sum_i(dequant(w[row,i]) * x[i])
// count must be multiple of 256
__global__ void glm_q4k_matvec(
    const uint8_t* __restrict__ w,  // [out_rows, count/256, 144]
    const float*   __restrict__ x,  // [count]
    float*         __restrict__ y,  // [out_rows]
    int out_rows, int count)
{
    int row = blockIdx.x * blockDim.x + threadIdx.x;
    if (row >= out_rows) return;
    float acc = 0.f;
    const int n_blocks = count / 256;
    for (int b = 0; b < n_blocks; b++) {
        const uint8_t* blk = w + (row * n_blocks + b) * 144;
        // decode FP16 d and dmin
        uint16_t d_bits, dm_bits;
        memcpy(&d_bits, blk + 0, 2);
        memcpy(&dm_bits, blk + 2, 2);
        const float d   = __half2float(__ushort_as_half(d_bits));
        const float dm  = __half2float(__ushort_as_half(dm_bits));
        const uint8_t* sc = blk + 4;
        const uint8_t* q  = blk + 16;
        const float*   xi = x + b * 256;
        for (int g = 0; g < 8; g++) {
            unsigned scale, minimum;
            if (g < 4) { scale = sc[g] & 63; minimum = sc[g+4] & 63; }
            else { scale = (sc[g+4]&15)|((sc[g-4]>>6)<<4);
                   minimum = (sc[g+4]>>4)|((sc[g]>>6)<<4); }
            const float ds  = d * (float)scale;
            const float dm_ = dm * (float)minimum;
            for (int i = 0; i < 32; i++) {
                const uint8_t byte = q[(g/2)*32 + i];
                const unsigned v = (g & 1) ? (byte >> 4) : (byte & 15);
                acc += (ds * (float)v - dm_) * xi[g*32 + i];
            }
        }
    }
    y[row] = acc;
}
```

**Optimized variant (warp-level, one warp per row):**
- Use `__shfl_down_sync` for warp-level reduction.
- Keep `d`, `dmin` in registers for each block.
- Unroll inner loop with `#pragma unroll`.

Validation: output must match CPU `q4_k_dot()` within max abs error < 2e-4 (float
rounding from successive FP16 scale multiplications).

---

### 2.2 Q6_K Dequantize + Dot Product

**Block format:** 210 bytes → 256 FP32 values

```
bytes  0-127: 4-bit low nibbles (128 bytes, 2 planes × 64 bytes)
bytes 128-159: 2-bit high parts (32 bytes)
bytes 192-207: 16 × signed int8 scales (16 groups of 16 elements)
bytes 208-209: d (FP16 overall scale)
```

```cuda
__global__ void glm_q6k_matvec(
    const uint8_t* __restrict__ w,
    const float*   __restrict__ x,
    float*         __restrict__ y,
    int out_rows, int count)
{
    int row = blockIdx.x * blockDim.x + threadIdx.x;
    if (row >= out_rows) return;
    float acc = 0.f;
    const int n_blocks = count / 256;
    for (int b = 0; b < n_blocks; b++) {
        const uint8_t* blk = w + (row * n_blocks + b) * 210;
        uint16_t d_bits; memcpy(&d_bits, blk + 208, 2);
        const float d = __half2float(__ushort_as_half(d_bits));
        const float* xi = x + b * 256;
        for (int i = 0; i < 256; i++) {
            const int h = i / 128, j = i % 128;
            const int plane = j / 32, l = j % 32;
            const uint8_t lo_byte = blk[h*64 + (plane%2)*32 + l];
            const unsigned lo = (plane < 2) ? (lo_byte & 15) : (lo_byte >> 4);
            const unsigned hi = (blk[128 + h*32 + l] >> (plane*2)) & 3;
            const int q = (int)(lo | (hi << 4)) - 32;
            const int sc_raw = (int8_t)blk[192 + i/16];
            acc += d * (float)sc_raw * (float)q * xi[i];
        }
    }
    y[row] = acc;
}
```

---

### 2.3 Q5_0 Dequantize + Dot Product

**Block format:** 22 bytes → 32 FP32 values

```
bytes 0-1:  d (FP16 scale)
bytes 2-5:  5th-bit high parts (4 bytes, 1 bit each of 32 values)
bytes 6-21: 4-bit low parts (16 bytes, nibble-packed)
```

```cuda
__global__ void glm_q50_matvec(
    const uint8_t* __restrict__ w,
    const float*   __restrict__ x,
    float*         __restrict__ y,
    int out_rows, int count)
{
    int row = blockIdx.x * blockDim.x + threadIdx.x;
    if (row >= out_rows) return;
    float acc = 0.f;
    const int n_blocks = count / 32;
    for (int b = 0; b < n_blocks; b++) {
        const uint8_t* blk = w + (row * n_blocks + b) * 22;
        uint16_t d_bits; memcpy(&d_bits, blk, 2);
        const float d = __half2float(__ushort_as_half(d_bits));
        const float* xi = x + b * 32;
        for (int i = 0; i < 32; i++) {
            const unsigned lo = (i < 16) ? (blk[6+i] & 15) : (blk[6+i-16] >> 4);
            const unsigned hi = (blk[2 + i/8] >> (i%8)) & 1;
            const int v = (int)(lo | (hi << 4)) - 16;
            acc += d * (float)v * xi[i];
        }
    }
    y[row] = acc;
}
```

---

### 2.4 MLA Latent KV Cache (GPU)

GLM-4.7 MLA stores per-token KV as a compressed latent vector (`C_KV`) of size
`KR + ROPE = 576` floats (or FP16 for efficiency). The GPU KV cache must:

```cpp
// 47 layers × max_context × 576 × sizeof(half) bytes
struct MlaGpuKvCache {
    void* device_ptr;    // GPU allocation [n_layers × max_ctx × 576 × sizeof(half)]
    size_t n_layers;
    size_t capacity;     // max tokens
    size_t position;     // current token count
    CudaAllocationLedger::Id ledger_id;
};

// Append one token's KV latent to cache
void mla_kv_cache_append(MlaGpuKvCache* cache, int layer,
                          const float* kv_latent_host, cudaStream_t stream);
```

This differs from `hf_cuda_kv_cache` (which stores expanded K/V heads). A new
struct is required.

---

## 3. Implementation Status

| Kernel | Required For | Status |
|---|---|---|
| `glm_q4k_matvec` | QKV, FFN gate/up, router, embedding | **NOT_IMPLEMENTED** |
| `glm_q6k_matvec` | FFN down projections, output logits | **NOT_IMPLEMENTED** |
| `glm_q50_matvec` | Attention output projection | **NOT_IMPLEMENTED** |
| MLA GPU KV cache | Autoregressive decode | **NOT_IMPLEMENTED** |
| SiLU elementwise | FFN gate activation | **NOT_IMPLEMENTED** (trivial) |
| Expert top-K select | MoE routing | **NOT_IMPLEMENTED** |

**Root cause for no implementation: VRAM insufficient (see GPU_HARDWARE_AUDIT.md).**

The kernel designs above are architecturally complete and ready to implement
when a ≥ 24 GiB GPU is available. The correctness reference is the existing
CPU implementation in `src/runtime/model/glm47/`.
