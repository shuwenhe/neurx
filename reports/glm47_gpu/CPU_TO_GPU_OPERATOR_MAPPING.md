# CPU-to-GPU Operator Mapping — GLM-4.7

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

This document maps every GLM-4.7 CPU operator to the existing or required GPU equivalent.
It is an engineering design record for future implementation when a GPU with ≥ 24 GiB VRAM
is available.

---

## 1. Architecture Constants

```
H       = 2048   (hidden dim)
HEADS   = 20     (attention heads)
LAYERS  = 47     (1 dense + 46 MoE)
VOCAB   = 154880
QR      = 768    (query LoRA rank)
KR      = 512    (KV LoRA rank)
NOPE    = 192    (non-RoPE dim)
ROPE    = 64     (RoPE dim)
VD      = 256    (value dim)
EXPERTS = 64     (MoE experts per layer)
MID     = 1536   (expert intermediate dim)
```

---

## 2. Operator Map

### 2.1 Embedding

| Step | CPU | File | GPU Required | Existing GPU | Status |
|---|---|---|---|---|---|
| Q4_K block decode | `decode_q4_k()` | `q4k.cpp` | Q4_K GPU dequant kernel | None | **MISSING** |
| Embedding row lookup | Direct mmap pointer | `model_cpu.cpp:52` | `cudaMemcpyAsync` row | `cuda_runtime_binding.cu` | PARTIAL |

**Gap:** The embedding weight is Q4_K (144 bytes → 256 FP32). A CUDA kernel must dequantize
one row on-GPU, or the row must be dequantized on CPU and copied to GPU.

---

### 2.2 RMSNorm

| CPU | File | GPU | File | Status |
|---|---|---|---|---|
| `rms_norm(x, w, y, n, eps)` | `cpu_backend.cpp` | `kernels::rms_norm` (BF16) | `hybrid_attention_cuda.cu` | **AVAILABLE** |

GPU kernel uses BF16; needs float→BF16 cast for activation input if running FP32 activations.

---

### 2.3 Quantized Matrix-Vector Multiply (CRITICAL — MISSING)

This is the dominant compute operation. Every projection (QKV, attention output, FFN) uses
one of the three quantized types.

| Tensor type | CPU impl | File | GPU kernel | Status |
|---|---|---|---|---|
| Q4_K matvec | `quant_matvec(type=12,...)` | `cpu_backend.cpp` | **None** | **MISSING** |
| Q6_K matvec | `quant_matvec(type=14,...)` | `cpu_backend.cpp` | **None** | **MISSING** |
| Q5_0 matvec | `quant_matvec(type=6,...)` | `cpu_backend.cpp` | **None** | **MISSING** |
| FP16 matmul | — | — | `cublasLtMatmul` | AVAILABLE |
| BF16 matmul | — | — | `cublasLtMatmul` | AVAILABLE |

**Required CUDA kernels (highest priority):**

```cuda
// Q4_K: 256 elements per 144-byte block
// scale `d` and min-scale `dmin` stored as FP16 at bytes 0-3
// 8 groups × 32 elements; scale/min packed at bytes 4-15
__global__ void q4k_dequant_matmul(
    const uint8_t* __restrict__ w,   // quantized weight rows [out_rows × blocks × 144B]
    const float*   __restrict__ x,   // input vector [cols]
    float*         __restrict__ y,   // output [out_rows]
    int out_rows, int cols           // cols must be multiple of 256
);

// Q6_K: 256 elements per 210-byte block
__global__ void q6k_dequant_matmul(
    const uint8_t* __restrict__ w,
    const float*   __restrict__ x,
    float*         __restrict__ y,
    int out_rows, int cols
);

// Q5_0: 32 elements per 22-byte block
__global__ void q50_dequant_matmul(
    const uint8_t* __restrict__ w,
    const float*   __restrict__ x,
    float*         __restrict__ y,
    int out_rows, int cols
);
```

Each kernel must be validated against the CPU reference (`cpu_backend.cpp`) with
max absolute error < 1e-4 versus FP32 reference.

---

### 2.4 MLA Attention

| Step | CPU | File | GPU Required | Existing | Status |
|---|---|---|---|---|---|
| Q latent proj (Q4_K matmul) | `quant_matvec` on `attn_q_a.weight` | `mla_cpu.cpp` | Q4_K matmul kernel | Missing | **MISSING** |
| Q latent RMSNorm | `rms_norm` | `mla_cpu.cpp` | `kernels::rms_norm` | `hybrid_attention_cuda.cu` | AVAILABLE |
| Q expansion (Q4_K matmul) | `quant_matvec` on `attn_q_b.weight` | `mla_cpu.cpp` | Q4_K matmul kernel | Missing | **MISSING** |
| KV latent proj (Q5_0 matmul) | `quant_matvec` on `attn_kv_a_mqa.weight` | `mla_cpu.cpp` | Q5_0 matmul kernel | Missing | **MISSING** |
| KV latent RMSNorm | `rms_norm` on KV latent | `mla_cpu.cpp` | `kernels::rms_norm` | AVAILABLE | AVAILABLE |
| RoPE on Q (interleaved) | `rope_interleaved` | `mla_cpu.cpp` | `kernels::partial_rope` | `hybrid_attention_cuda.cu` | AVAILABLE |
| KV latent cache (store) | `MlaCache::append` | `mla_cpu.cpp` | GPU device buffer + position | None for MLA latent | **MISSING** |
| Causal attention (scores) | `causal_attention` | `cpu_backend.cpp` | Custom attention kernel | Partial (`gated_gqa`) | PARTIAL |
| Attention output proj (Q5_0) | `quant_matvec` | `mla_cpu.cpp` | Q5_0 matmul kernel | Missing | **MISSING** |

**MLA KV cache on GPU:**
GLM-4.7 uses compressed MLA: only the latent vector `C_KV ∈ ℝ^{KR}` is stored per token
(not expanded K/V heads). The KV cache stores KR+ROPE = 576 FP16 values per token per layer.
No existing NeurX GPU KV cache implements this latent-KV format; `hf_cuda_kv_cache` stores
full expanded heads.

---

### 2.5 Dense FFN (Layer 0 only)

| Step | CPU | GPU | Status |
|---|---|---|---|
| Gate projection (Q4_K, H→10240) | `quant_matvec` | Q4_K matmul kernel | **MISSING** |
| Up projection (Q4_K, H→10240) | `quant_matvec` | Q4_K matmul kernel | **MISSING** |
| SiLU gate | `silu(gate) × up` | Custom elementwise kernel | MISSING (but trivial) |
| Down projection (Q4_K, 10240→H) | `quant_matvec` | Q4_K matmul kernel | **MISSING** |

---

### 2.6 MoE FFN (Layers 1–46)

| Step | CPU | GPU | Status |
|---|---|---|---|
| Router (Q4_K matmul, H→64) | `quant_matvec` on `ffn_gate_inp` | Q4_K matmul kernel | **MISSING** |
| Sigmoid + bias selection | `route_experts` | Elementwise + partial sort | MISSING |
| Expert gate proj (Q4_K, H→MID per expert) | `quant_matvec` on `ffn_gate_exps[:,e,:]` | Q4_K batched expert matmul | **MISSING** |
| Expert up proj (Q4_K, H→MID per expert) | `quant_matvec` on `ffn_up_exps[:,e,:]` | Q4_K batched expert matmul | **MISSING** |
| SiLU + multiply | `expert()` | Elementwise kernel | MISSING (trivial) |
| Expert down proj (Q6_K, MID→H per expert) | `quant_matvec` on `ffn_down_exps[:,e,:]` | Q6_K batched expert matmul | **MISSING** |
| Shared gate proj (Q4_K) | `quant_matvec` on `ffn_gate_shexp` | Q4_K matmul | **MISSING** |
| Shared up proj (Q4_K) | `quant_matvec` on `ffn_up_shexp` | Q4_K matmul | **MISSING** |
| Shared down proj (Q4_K) | `quant_matvec` on `ffn_down_shexp` | Q4_K matmul | **MISSING** |
| Expert aggregation | `result[j] += weights[i]*z[j]` | Reduction kernel | PARTIAL (hybrid_moe_bf16.cu has BF16 version) |

**Note on existing MoE CUDA (`hybrid_moe_bf16.cu`):**
The existing MoE CUDA implementation works with **BF16 weights** loaded from safetensors
(Qwen35). GLM-4.7 weights are Q4_K/Q6_K in GGUF format. The BF16 router and expert kernels
cannot be directly reused for quantized inputs without a dequantization step or new kernels.

---

### 2.7 Output Logits

| Step | CPU | GPU | Status |
|---|---|---|---|
| Final RMSNorm | `rms_norm` | `kernels::rms_norm` | AVAILABLE |
| Q6_K matmul (H→VOCAB=154880) | `quant_matvec` on `output.weight` | Q6_K matmul kernel | **MISSING** |

This is the largest single matmul: VOCAB × H = 154880 × 2048 = 317M operations.

---

## 3. Summary

| Category | Available on GPU | Missing |
|---|---|---|
| RMSNorm, RoPE, Softmax, Residual | ✅ | — |
| BF16/FP16 matmul (cuBLAS) | ✅ | — |
| Q4_K dequant+matmul kernel | ❌ | Required for every projection |
| Q6_K dequant+matmul kernel | ❌ | Required for FFN down + output logits |
| Q5_0 dequant+matmul kernel | ❌ | Required for attn output |
| MLA latent KV cache (GPU) | ❌ | Required for autoregressive decode |
| Expert batched matmul (Q4K/Q6K) | ❌ | Required for 46 MoE layers |

**All quantized matmul kernels are missing.** These account for ≥ 95% of model compute.
No GPU inference path exists for GLM-4.7 without implementing them.
