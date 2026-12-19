# Phase 5.11 implementation report

**Overall: PENDING.** The mRoPE temporary now uses two independently tracked leases and the gateway build isolates caller-reported legacy completion APIs. The general production resource contract and requested end-to-end concurrency, shutdown and pointer-escape guarantees are not complete. No actual hardware fault or in-process recovery is claimed.

## Baseline and architecture

Git HEAD `cc3f871be29d976aa6105eb41419c9e2df1557f0`; uncommitted Phase 5.7–5.10 work and prior evidence were preserved. Original gateway SHA-256 `da8c864d8ff1b97e8f6ad2d436bbe61de3040d1e1561ef8d9420ed74a1336933`; Phase 5.10 isolated binary `a83e64ac36f1958fe50a8a46a555145afacfeebfd4a5ace72c27d7f999c14d57`. Recorded Phase 5.10 selected source/test hashes matched the current baseline; this is not independent proof of full binary-to-source correspondence.

`CudaAllocationLedger` now gives each `CudaResourceUse` a separate process-local lease ID and records its stream and event. An allocation remains IN_USE until every active lease successfully records, synchronizes and completes its own event. Release and acquisition are serialized by the ledger mutex. Quarantine from an abandoned lease or a caught submission/completion exception blocks further lease submissions and release. Lease submission executes under the ledger mutex, so callbacks must not re-enter it; latency and global lock contention are unmeasured. Lease and allocation histories are retained indefinitely.

The mRoPE position allocation registers as lease-enforced and obtains separate query and key leases before GPU access. Its copies and kernels use a noncopyable `CudaScopedAccess`. `copy_from_host` bounds-checks and enqueues on the captured stream; `launch` exposes the device pointer only inside a callback, but C++ does not prevent the callback from retaining it or submitting work on another stream. The position source vectors remain alive until the existing device-wide synchronization. The session quarantines and retains on uncertainty. The actual production path uses two leases on the default stream; non-default multi-stream production inference was not tested.

The gateway build defines `NEURX_PRODUCTION_LEDGER_ENFORCEMENT`: legacy caller-reported begin/completion methods and the raw `submit` API are omitted, and allocation registrations are forced into lease mode. The lease's internal completion methods are private. Compatibility methods remain available in builds without the macro. A source audit and `tests/inference_server/phase511_legacy_guard.sh` document and check these boundaries. Alternate builds, unmanaged CUDA resources and raw callback pointer escape remain bypasses; this is not universal enforcement. See `PHASE5_11_POINTER_ESCAPE_AUDIT.md`.

## Tests and limitations

- The original real-CUDA two-lease test failed because a second lease was denied (`phase511/red.log`); the final real-CUDA test passed two consumer streams, release denial while one was pending, concurrent completion, duplicate completion rejection and retention/submission denial after abandonment (`phase511/reproduction-final.log`). The test uses a host callback as a deterministic gate; it is a component test, not model cancellation or hardware-failure validation.
- A separate red test exposed a caught submission exception that did not quarantine immediately (`phase511/error-red.log`). The final test passed after immediate quarantine was added. Prior Phase 5.7–5.10 scripts passed against the final source (`phase511/phase57_attention-verified-regression.log`, `phase511/phase58-verified-regression.log`, `phase511/phase59-verified-regression.log`, `phase511/phase510-verified-regression.log`). These include simulated event creation/recording failure and previous mRoPE checks.
- Production-mode attention component test passed and recorded two leases and a released mRoPE allocation (`phase511/reproduction-final.log`). Reproduce the scoped host, host-ASan, CUDA and compile-negative checks with `tests/inference_server/phase511_run.sh`. The saved reproduction log includes compile-negative checks for the legacy and private lease methods.
- Host ASan passed on the acquisition/release race test. ThreadSanitizer could not start, exit 66 with `unexpected memory mapping` (`phase511/tsan.log`), so concurrent race freedom is not established. Compute Sanitizer exited 13 because its injection library was not found (`phase511/compute-sanitizer.log`); GPU sanitizer is BLOCKED.
- Tests do not cover actual CUDA event failure, deterministic completion-versus-quarantine race, session destruction with active leases, actual CUDA allocator address reuse, or gateway cancellation/shutdown with pending work. The existing 1,000-iteration host acquisition/release race uses a start gate and is not a complete deterministic schedule proof. No model, persistent attention, KV cache, MoE or vision ownership migration was attempted.

## Acceptance criteria

| Criterion | Status | Evidence and limitation |
| --- | --- | --- |
| Multiple independent consumers supported | BLOCKED | Two scoped CUDA leases pass; full production concurrency and failure matrix remain unproven. |
| Independent completion dependencies tracked | BLOCKED | Per-lease CUDA events and IDs in scoped tests; other CUDA allocations and external operations untracked. |
| Release waits for every consumer | BLOCKED | Two-stream gated component test passes; production-wide submission and shutdown races untested. |
| Abandoned leases quarantine resources | BLOCKED | Scoped component test passes; session destruction and all production paths untested. |
| Raw-pointer escape audit completed | BLOCKED | Known source paths documented; arbitrary C++ pointer escape and opaque external operations cannot be exhaustively proven absent. |
| Scoped access mechanism implemented | PASS | Noncopyable `CudaScopedAccess` is used by mRoPE; kernel launch callback still sees a raw pointer. |
| Stale resource generations rejected | BLOCKED | Existing synthetic same-address registration test; actual CUDA pointer reuse and global lifecycle untested. |
| Legacy completion APIs retired or safely isolated | BLOCKED | Gateway macro removes APIs and negative compile tests pass; alternate builds retain compatibility APIs. |
| New production code cannot silently bypass tracked completion | BLOCKED | Gateway-mode legacy calls fail compilation, but code can use unmanaged pointers or escape from a scoped callback. |
| Deterministic concurrency tests pass | BLOCKED | Gated pending-consumer and concurrent completion tests pass; completion-versus-quarantine and session destruction schedules remain untested; TSan blocked. |
| Real CUDA multi-consumer tests pass | PASS | Two streams, independent leases and event completions pass in scoped component harness. |
| Existing mRoPE production integration passes | BLOCKED | Two-lease production-source component test passes; one pending/uncertain consumer was not injected through the full production gateway. |
| Remaining subsystem gaps documented | PASS | Separate audit identifies known gaps and limitations; completeness of external-library allocation coverage is not claimed. |

## Separately testable migration order

1. Persistent attention: register each weight/workspace before use; exercise initialization failure, reuse, and shutdown against actual layer tests before proceeding.
2. KV cache: track persistent ownership and all read/write stream dependencies; test cancellation and reset while work is outstanding.
3. Model-session workspaces: propagate session ownership and reconcile incomplete construction and destruction; run model-session failure injection.
4. MoE: register expert/cache/routing/workspace allocations and test failed cleanup with pending consumer streams.
5. Vision: migrate scoped temporary and library boundaries; test exception unwinding and cuBLAS dependency completion.
6. Request cancellation: join request state to lease ownership and test prefill/decode cancellation with pending work.
7. Scheduler shutdown: prevent new submissions and reconcile active leases while draining queued requests; test controlled concurrent cancellation.
8. Gateway shutdown: join workers and reconcile all owners; retain uncertain resources to process teardown and verify fresh-process recovery.

## Final binary and real-model check

The final isolated gateway `/tmp/neurx-phase511-final/neurx_serve` has SHA-256 `15a098280696519ee32f7f19e29d04eb73ed88eaef67a5b156fb2a736b95a3fe`. The original production binary was not overwritten. The exact build command is in `phase511/production-final-build.log`; selected source hashes before and after are in `phase511/final-source-before.sha256` and `phase511/final-source-after.sha256`, and the tracked diff is in `phase511/source-final.diff`. The new lease header and tests are untracked files whose hashes are recorded separately. The binary includes uncommitted work based on HEAD and is not asserted to correspond to that commit alone; no new commit was created.

One real Qwen3.6 image request on that exact final binary returned HTTP 200 and a nonempty token (`phase511/multimodal-final-probe.log`, `phase511/multimodal-final-server.log`). The image path supplies mRoPE positions, exercising the production two-lease attention path. This is one scoped inference, not a repeated numerical, cancellation or shutdown test. GPU usage was 502 MiB before and after; snapshots do not prove leak freedom.
