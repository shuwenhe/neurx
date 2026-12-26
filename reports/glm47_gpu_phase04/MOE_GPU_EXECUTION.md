# MoE GPU execution

**PASS, scoped component.** `moe_cuda_component.{h,cu}` performs FP32 router projection, sigmoid-based top-4 with the checkpoint's selection bias, normalized weights scaled by 1.8, Q4_K gate and up projections, SiLU multiplication, Q6_K down projection, shared expert and weighted aggregation. The router executes on GPU; host orchestration reads four IDs and packs only those expert slices before GPU expert computation. No CPU model-computation fallback occurs in the GPU path; CPU evaluation is a separate test reference.

`tests/glm47_gpu_phase04/run_tests.sh MODEL` exited 0. Three sequential real-weight fixtures selected GPU/CPU-identical experts `[46,14,30,24]`, `[29,51,33,7]`, then `[46,14,30,24]`; router max error 0, weight max error 2.98023e-8, final MoE errors 2.08616e-7 / 2.34693e-7 / 2.08616e-7. Each fixture transferred 24,477,696 bytes of selected-expert weights plus 6,119,424 shared-expert bytes. Compute Sanitizer memcheck exited 0, zero errors. These tests ran separate single-token fixtures, not batched GPU dispatch or cache hits.

**NOT_TESTED:** production batching, layer-integrated cache hits/evictions, malformed GGUF mutation tests, concurrent dispatch, and precision or routing stability across every checkpoint layer/input. The low-level component requires caller-validated tensor metadata, byte extents and ledger ownership.
