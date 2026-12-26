# Phase 0.5 final acceptance

**Overall: BLOCKED.** The requested full 47-layer GPU inference, logits and generation are not implemented or validated. The work establishes a real-weight, GPU-resident two-layer test and an expert-cache-integrated test, but neither is a serving-ready model session.

| Capability | Status | Evidence or limitation |
| --- | --- | --- |
| GPU-resident consecutive layers | PASS | Layers 1 and 2 in one process; no intermediate activation file or host transfer; CPU maximum absolute errors 2.68221e-7 and 3.57628e-7. |
| Real MoE expert cache | PARTIAL | Actual routed MoE invokes the cache with atomic ledger ownership of expert and workspace. Eight misses then eight hits match CPU. Shared experts still stream; production lifecycle is not validated. |
| Expert cache hit, miss, eviction | PARTIAL | Hit and miss in the decoder test; separate concurrent-request test exercises one-slot eviction and serialization. Concurrent production eviction remains unproven. |
| Two-layer Compute Sanitizer | PASS | Both two-layer variants: zero memcheck errors, `SANITIZER_LOG.txt`. |
| Allocation and event ownership | PARTIAL | Group reservation, event completion and injected post-submission failure quarantine tested. Full production ownership/lifecycle remains unproven. |
| Cancellation, shutdown, concurrent destruction | NOT TESTED | No production GPU serving session was introduced. |
| Four, eight, sixteen, 47 layers | BLOCKED | No generalized decoder session and earlier P0 production lifecycle obligations remain unresolved. |
| Final norm, LM head, logits | NOT TESTED | Not implemented in this path. |
| GPU autoregressive generation, 32 tokens | BLOCKED | No full forward, cached decoder, GPU logits or sampling. |
| GPU performance and CPU comparison | NOT TESTED | No comparable full inference run; no speedup claimed. |
| Phase 0.2 regression | PASS | `PHASE02_REGRESSION_LOG.txt`; command below exited 0. |
| Phase 0.4 regression | PASS | Before and after modifications; both commands exited 0, with post-modification output in `PHASE04_REGRESSION_LOG.txt`. |
| Qwen regression | NOT TESTED | No unrelated Qwen source changes. |

Commands (model path abbreviated below as `$MODEL`, defined explicitly):

```bash
MODEL=/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf
tests/glm47_gpu_phase02/run_tests.sh "$MODEL"
tests/glm47_gpu_phase04/run_tests.sh "$MODEL"
tests/glm47_gpu_phase05/run_tests.sh "$MODEL"
NEURX_COMPUTE_SANITIZER=1 tests/glm47_gpu_phase05/run_tests.sh "$MODEL"
```

All four commands above exited 0. The sanitizer run preceded the addition of the standalone failure and concurrency checks; its two real-weight paths did not change afterwards. The individual suite results, commands, numerical outputs, hashes and constraints are recorded in the adjacent reports and logs. All measured computation uses native NeurX CUDA components with host-resident weight streaming. CPU calculations are independent references only. The original working tree was preserved; no production binary was overwritten.
