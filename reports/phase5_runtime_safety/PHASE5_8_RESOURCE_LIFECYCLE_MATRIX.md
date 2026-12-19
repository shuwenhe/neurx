# Phase 5.8 resource lifecycle matrix

Overall coverage is partial. The only CUDA allocation routed through the new authority is the mRoPE position temporary in `FullAttentionSession::forward`. The gateway's existing per-request `ResourceLedger` remains a logical borrowed-reference ledger; it is not a CUDA allocation authority. The new process-wide `CudaAllocationLedger` in the same header is the release authority for this slice only. Other device allocations retain their pre-existing ownership mechanisms.

```text
cudaMalloc -> REGISTERED -> IN_USE -> COMPLETION_PENDING -> COMPLETED -> RELEASED
                              \              \                  \
                               +--------------+------------------> QUARANTINED
```

`cudaMalloc` and registration are sequential; there is no stored ALLOCATED state. The owner is the attention `Impl` address, request is not tracked for this session-owned temporary, device and default-stream identity are recorded, and an event handle is recorded as its dependency. Events are created and recorded after the kernels, then device and event synchronization must succeed before COMPLETED; the event is destroyed before release. The release callback executes under the ledger lock only from COMPLETED with the correct owner. If registration fails or throws after allocation, the temporary is retained without a ledger entry and the attention session is quarantined; this preserves memory but is not complete accounting. Any CUDA or exceptional failure with a registered temporary quarantines the entry and session, preventing ledger release and attention reset/reuse. The process lifetime is the retention boundary; this is not in-process recovery.

| Resource / operation | Current ownership and dependency | Evidence | Remaining gap |
| --- | --- | --- | --- |
| mRoPE positions, normal release | Process-wide ledger; owner is attention session; default stream and event; CUDA free only via COMPLETED ledger release | `phase58/attention-test.log`, `phase58/reproduction.log` | Only one allocation site; no gateway multimodal integration test; event destroy and free failure not injected. |
| mRoPE positions, simulated synchronization error | Ledger quarantines; attention session retained through process teardown | `phase58/attention-test.log`; pointer remains a CUDA allocation | Injection occurs after successful real device synchronization; it does not create actual uncertain hardware completion. |
| Ownership transfer, missing registration, duplicate release, pending release | Host ledger state checks and release callback denial | `phase58/ledger.log`, `phase58/asan.log` | Host-only; transfer is not used in the actual attention path and concurrent stress was not performed. |
| Persistent attention weights, buffers and KV cache | Existing per-session local vector | Prior Phase 5.7 tests only | Not integrated with new ledger. |
| Model session, decoder/DeltaNet, MoE and vision buffers | Existing independent allocation and cleanup | Baseline inventory | Not integrated; initialization and exception cleanup uncertainty remains. |
| Gateway request, scheduler and shutdown | Existing logical reference ledger, scheduler, gateway session health | Host regression, prior reports | No end-to-end reconciliation with GPU allocation authority. |

Current ledger records retain released entries indefinitely and registration scans entries; scalability and bounded storage are unverified. It has no durable transition trace, no cross-stream dependency set, no CUDA handle ownership protocol beyond this one event, no generation-exhaustion policy, and no process-wide shutdown reconciliation. This is not yet the requested complete production ownership architecture.
