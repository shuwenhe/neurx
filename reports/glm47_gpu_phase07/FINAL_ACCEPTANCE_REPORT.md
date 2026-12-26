# Phase 0.7 acceptance

**Overall: PARTIAL.** A synchronous test harness executes all 47 actual checkpoint decoder layers continuously on GPU at position zero, including dense layer 0 and cached expert MoE layers 1–46. Every checked output and routing decision matches the CPU reference within the existing tolerances, and full-path Compute Sanitizer reports zero memory errors. The standalone `GlmGpuDecoder` interface also passed two bit-identical full forwards from ledger-owned device input to device output. It is an experimental synchronous single-position interface, not a production serving interface; cached autoregressive execution was not tested.

| Requirement | Status | Evidence and limits |
| --- | --- | --- |
| Checkpoint architecture and tensor validation | PASS | CPU model validates 47 layers and all 844 tensors; execution fixture checks layer-specific types and dimensions. |
| Four layers | PASS | Actual layers 0–3, CPU intermediates and routes; memcheck zero errors. |
| Eight layers | PASS | Actual layers 0–7, CPU intermediate and route comparisons; Q4_K and Q6_K expert down handled. |
| Sixteen layers | PASS | Actual layers 0–15 and per-layer comparison; layer-15 submitted-operation failure quarantines workspace and cache. |
| 47 layers | PASS | Single-token, single-position test; per-layer numerical comparison and actual GPU expert-cache dispatch, no host activation handoff. |
| GPU expert cache and ledger | PARTIAL | Real decoder path uses cache and ledger. The previous phase's hit/miss, eviction and failure tests pass; production concurrent destruction and cancellation remain unproven. |
| Full-path Compute Sanitizer | PASS | `FULL_DECODER_API_MEMCHECK_LOG.txt`: exit 0, `ERROR SUMMARY: 0 errors`, including the standalone interface. |
| Reusable GPU decoder session / `forward` API | PASS | `GlmGpuDecoder::forward` accepts ledger-registered GPU buffers, executes all layers and returns GPU-resident hidden states. Single position, synchronous device 0 only; no production serving. |
| Incremental or cached autoregressive forward | NOT TESTED | Test is fixed to position zero and capacity one. |
| Reusable workspace and device handoff | PASS | Two persistent activation buffers and shared attention/MoE workspaces; snapshots device-to-device for post-run validation. |
| Atomic transaction / ledger safety | PARTIAL | Phase 0.5 component checks, phase 510 race and event-failure tests, and deep injected failure pass; full concurrent session lifecycle not validated. |
| Allocation rollback, cancellation and shutdown | NOT TESTED | No asynchronous production serving was introduced. |
| GPU memory, performance | PARTIAL | Allocation high-water samples and host wall times recorded, not true peak VRAM or GPU-only inference timing. |
| Phase 0.2, 0.4, 0.5 regression suites | PASS | Each post-change command exited 0; individual logs retained. |
| GPU logits, text generation | NOT TESTED | Outside this single-position decoder harness; no generation or speedup claim. |

Reproduction (all commands below exited 0):

```bash
MODEL=/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf
tests/glm47_gpu_phase02/run_tests.sh "$MODEL"
tests/glm47_gpu_phase04/run_tests.sh "$MODEL"
tests/glm47_gpu_phase05/run_tests.sh "$MODEL"
tests/glm47_gpu_phase07/run_tests.sh "$MODEL" 4
tests/glm47_gpu_phase07/run_tests.sh "$MODEL" 8
tests/glm47_gpu_phase07/run_tests.sh "$MODEL" 16
NEURX_P07_INJECT_FAILURE=1 tests/glm47_gpu_phase07/run_tests.sh "$MODEL" 16
NEURX_COMPUTE_SANITIZER=1 tests/glm47_gpu_phase07/run_tests.sh "$MODEL" 47
tests/inference_server/phase510_run.sh
```

The first 8-layer attempt exited 1 on the type mismatch noted in `NUMERICAL_ERROR_ANALYSIS.md`; it was fixed and rerun successfully. Individual logs contain binary SHA-256 hashes and actual output. Separate normal milestone runs preceded the final workspace-reuse change; the final 47-layer memcheck run covers those layers after that change.

Git HEAD: `2232252695703275277ffcb4bcf063dcc0152fe2`. The starting tree had a modified `src/serving/native/resource_ledger.h` and untracked phase 0.2, 0.4 and 0.5 GPU components/reports/tests; these were preserved. This phase modifies the existing untracked layer, MoE and expert-cache components and adds `decoder_gpu.{h,cu}` and phase 0.7 tests/reports. Checkpoint: 18,132,721,120 bytes, SHA-256 `a53ccc46b2a48e4b29b97f1d5828902a9d8701e74c3f7c2f5331c136b66c728b`. NVIDIA GeForce RTX 4060 Ti, 16,380 MiB, driver 580.196.07; CUDA toolkit/nvcc 12.0.140; g++ 11.5.0. Test binaries were built in temporary directories; no production binary was overwritten.
