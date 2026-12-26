# Phase 0.8 acceptance

**Overall: PARTIAL.** Native synchronous GPU inference successfully processed a real Chinese prompt and generated all 39 CPU-reference greedy IDs through EOS. This is an experimental, single-sequence implementation with host-resident weight streaming, not production asynchronous serving. Some requested lifecycle checks and an independent uncached attention comparison remain untested.

| Requirement | Status | Evidence or limit |
| --- | --- | --- |
| Final RMSNorm, Q6_K LM head, FP32 logits, masked GPU argmax | PASS | Actual 154,880 logits and selected token compared with native CPU; empty-mask sentinel tested. |
| Stop-token handling | PASS | IDs 154820, 154827 and 154829 follow the existing native CPU policy; the real run terminated at 154827. |
| Persistent MLA latent/rotary cache | PASS | One ledger-registered attention workspace per layer; actual positions 0–2 numerically compared. |
| Prompt prefill and cached decode | PASS | 31 real prompt IDs, 39 generated IDs through EOS exactly match the separately recorded CPU run. |
| 32 consecutive generated GPU tokens | PASS | The EOS-terminated run produced 39; the first 32 and entire sequence match CPU IDs. |
| Cached versus uncached attention | PARTIAL | Fresh CPU and GPU prefix replays agree; there is no separate uncached full-prefix attention implementation for comparison. |
| Multiple sequences and reuse | PARTIAL | Separate session and reset checks; production concurrent destruction and cancellation are not validated. |
| Numerical intermediates | PARTIAL | Hidden state and full logits validated at positions 0–2. Per-layer numeric values at every prompt position are not captured. |
| Runtime safety | PARTIAL | Ledger-managed memory, completion events, injected submission failure and prior cache tests pass; allocation, update, event creation, synchronization failure, cancellation and shutdown remain untested for this path. |
| Compute Sanitizer | PASS | Output-head and three-position cached/replay paths exited 0 with zero memcheck errors; full 39-token generation was not run under memcheck. |
| Performance | PARTIAL | Actual prefill, TTFT, decode throughput, RSS and sampled system-wide GPU utilization recorded; full transfer accounting and controlled CPU/GPU comparison not available. |
| Production asynchronous serving | NOT TESTED | Explicitly excluded; no integration was made. |

Reproduction:

```bash
MODEL=/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf
tests/glm47_gpu_phase07/run_tests.sh "$MODEL" 47
NEURX_COMPUTE_SANITIZER=1 tests/glm47_gpu_phase08/run_tests.sh "$MODEL"
tests/glm47_gpu_phase08/run_generation.sh "$MODEL" 64
```

The generation and post-change phase 0.7 commands exited 0; exact output, temporary-binary SHA-256, token IDs and elapsed time are preserved in the adjacent logs. The final phase 0.8 test command exited 0; both component memchecks reported zero errors. A separate normal rerun passed at the stricter phase 0.7 numerical tolerance. The initial 32-token binary passed but its shell wrapper exited 2 because it was edited during the live run; the unchanged subsequent EOS test exited 0.

Starting Git HEAD `2232252695703275277ffcb4bcf063dcc0152fe2`; starting working tree contained a modified resource ledger and untracked GPU components/tests/reports from earlier phases. Those were preserved. Model size 18,132,721,120 bytes, SHA-256 `a53ccc46b2a48e4b29b97f1d5828902a9d8701e74c3f7c2f5331c136b66c728b`; NVIDIA GeForce RTX 4060 Ti, driver 580.196.07, 16,380 MiB; nvcc 12.0.140, g++ 11.5.0. No production binary or asynchronous serving path was changed.
