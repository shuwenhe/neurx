# P0.6 CPU Optimization Implementation

## Result: PASS for fused Q4_K AVX2 matvec

## Scope

Modified:

- `src/runtime/model/glm47/q4k.cpp`
- `src/runtime/model/glm47/cpu_backend.cpp`
- `tests/glm47/q4k_test.cpp`

No production gateway code or checkpoint was modified by this optimization.

## What changed

`quant_matvec` previously decoded every Q4_K 144-byte block into a 256-float
temporary array and then performed a second scalar loop. Q4_K rows now call a
fused block dot product:

- immutable access directly to mmap-backed checkpoint bytes;
- no 256-float per-block decode destination for Q4_K matvec;
- runtime CPU detection for AVX2 + FMA;
- AVX2/FMA vector conversion and multiply-add on 8 floats at a time;
- portable scalar fallback when AVX2/FMA is unavailable or on non-x86 builds.

`decode_q4_k` remains unchanged for embedding decode and parity tests. Tensor
ownership, shapes and row strides are unchanged. Existing bounds/shape checks
still run before the optimized path.

## Safety and portability

- Existing matrix byte bounds checks run before row dispatch.
- Q4_K count must remain a multiple of 256.
- The checkpoint remains read-only mmap ownership; no tensor view escapes the
  model lifetime.
- No alignment assumption is made for checkpoint or activation pointers.
- x86 SIMD code is compile-guarded; ARM and non-AVX2 builds retain scalar code.
- ASan + UBSan passed the Q4_K and CPU backend suites.

## Correctness

- Synthetic Q4_K decode remained bit-exact.
- Fused dot passed the scalar reference tolerance.
- F32/Q4_K batched matmul, Q5_0, Q6_K, RMSNorm and softmax passed.
- Across all 47×2048 layer outputs, final hidden and 154,880 logits, the
  optimized vs baseline trace was:
  - 253,184 finite values
  - maximum absolute difference: `0.0004692`
  - RMS difference: `0.0000186177`
  - identical argmax token `3422`
- Independent NumPy scalar-formula reference passed:
  - layer 46 max absolute error `0.000159029235`
  - sampled-logit max absolute error `0.000095112183`
  - no tolerance was changed.
- Optimized 64-token generation exactly matched the baseline 64 IDs and output.

## Not implemented in this phase

- Fused Q6_K/Q5_0 dequantization.
- ARM NEON kernels.
- RMSNorm/RoPE/attention SIMD.
- Multithreaded matrix rows or NUMA scheduling.

The remaining Q6_K hotspot is the recommended next incremental optimization.

