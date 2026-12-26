# Quantized CUDA kernels — PARTIAL

`src/runtime/model/glm47/quant_cuda.cu` implements independently callable Q4_K, Q6_K and Q5_0 packed dequantization and FP32-input/FP32-output batched matrix multiplication. Scale values use the format's actual FP16 fields; activations and accumulators are not silently converted to FP16. Each matrix result is accumulated by one CUDA thread; this is a correctness reference, not an optimized kernel. Launchers validate quantization type, shape, overflow, packed-weight byte count and declared input/output buffer sizes before launch. They are low-level functions: the caller must independently establish ledger ownership and ensure the declared lengths match its registered allocations; they are not yet safe serving APIs.

`tests/glm47_gpu_phase02/run_tests.sh /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf` — exit 0. Test operands use the actual checkpoint, all rows and columns for the matrices below, three FP32 vectors, the CPU reference and ledger transactions. Dequantization covers every element in those matrices; the stated errors are maximum absolute differences.

| Tensor / type | Matrix / batch | Dequant error | Matmul error | One unsanitized measurement |
| --- | --- | --- | --- | --- |
| `blk.0.attn_q_a.weight` / Q4_K | 768 × 2048 / 3 | 0 | 2.5034e-6 | dequant 0.116512 ms, matmul 1.0025 ms |
| `blk.1.ffn_down_exps.weight` first expert / Q6_K | 2048 × 1536 / 3 | 0 | 0 | dequant 0.040960 ms, matmul 0.354624 ms |
| `blk.0.attn_k_b.weight` first head / Q5_0 | 512 × 192 / 3 | 0 | 0 | dequant 0.005728 ms, matmul 0.023552 ms |

The tests reject truncated weights, input and output buffers. Device allocations are registered with the CUDA allocation ledger, and group transaction completion events are waited before readback or release. Numerical tolerance is `1e-6 + 1e-6 * |reference|` for decoded values and `2e-4 + 2e-4 * |reference|` for matmul. Tests cover representative full-size matrices, not every tensor, exceptional FP16 scale, synthetic extreme value, input alias or device-error case.

Compute Sanitizer memcheck on the final numerical test exited 0 with `ERROR SUMMARY: 0 errors`. The distribution's `/usr/bin/compute-sanitizer` initially exited 13 because it could not find its injection library. A temporary directory containing a copy of that executable plus symlinks to `/usr/bin/TreeLauncherSubreaper` and `/usr/lib/nvidia-cuda-toolkit/compute-sanitizer/*.so` allowed the check. The successful command was `/tmp/neurx_compute_sanitizer/compute-sanitizer --tool memcheck --error-exitcode=97 /tmp/neurx_glm47_quant_cuda_test4 MODEL`, where MODEL is the checkpoint path above. Sanitizer-instrumented timings are not benchmark data.
