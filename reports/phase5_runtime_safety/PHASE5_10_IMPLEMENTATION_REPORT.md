# Phase 5.10 implementation report

**Overall: PENDING.** A scoped CUDA resource-use lease now protects the existing mRoPE position-buffer path. It does not meet the requested general execution contract or model-wide integration. Actual CUDA hardware failures, production cancellation races and shutdown with pending leases were not tested.

## Baseline and architecture

HEAD `cc3f871be29d976aa6105eb41419c9e2df1557f0`; Phase 5.7–5.9 tracked modifications and untracked reports were preserved. Original production gateway SHA-256 `da8c864d8ff1b97e8f6ad2d436bbe61de3040d1e1561ef8d9420ed74a1336933`; previous Phase 5.9 isolated binary `8acfc8b0b775ef75bff14f0469e973c2cc7538f2a161c394d3a0b213071a8c93`. Prior Phase 5.9 source/test hashes matched their recorded values; no independent full-source provenance proof was established for the previous binary.

`backend/platform/cuda/cuda_resource_use.cuh` adds a noncopyable scope-bound `CudaResourceUse` for one ledger allocation generation, owner, address, device and stream. It acquires the ledger's checked use state before invoking submission callbacks, creates its own CUDA event, records and synchronizes it internally, and marks completion only after successful CUDA calls. A failed or abandoned lease quarantines instead of inferring completion from its destructor. `begin_use_checked` additionally checks owner, address and device; the monotonically increasing allocation ID acts as a process-local generation, and ID wrap to zero is rejected. `FullAttentionSession::forward` routes its position-buffer H2D copies and both mRoPE kernels through this lease; the kernel callback receives the actual stream and the lease owns the completion event. The pre-existing device-wide synchronization remains.

The implementation has one active lease per resource, not simultaneous independent consumer leases. The ledger retains its previous states (REGISTERED, IN_USE, COMPLETION_PENDING, COMPLETED, RELEASED, QUARANTINED), rather than all requested lease states, and has no request or consumer identity. `submit` exposes a raw pointer to a callback that can retain it or use another stream. The original caller-reported completion APIs are still public. Thus the contract is not universally enforceable and no claim is made that untracked GPU access is impossible. The lease records its event after the existing device-wide synchronization in this path; it does not demonstrate cancellation while work is pending. See `PHASE5_10_EXECUTION_BOUNDARY_AUDIT.md` for bypasses and unmanaged model, attention, MoE, vision, external library, cancellation and shutdown paths.

## Validation and provenance

- A real-CUDA attention test initially failed because event-failure seams did not exist (`phase510/red.log`). With the lease, simulated event-creation and event-recording failures caused quarantine, reset rejection and retained CUDA pointers (`phase510/event-test.log`, `phase510/reproduction-final.log`). They are simulated host-side injections, not hardware errors.
- A real-CUDA component test demonstrated that an abandoned submitted lease quarantines and retains the allocation; it also checked stale-ID rejection after **synthetic** same-address re-registration, plus null and wrong-owner rejection (`phase510/reproduction-final.log`). The test does not show actual CUDA allocator address reuse or a production multi-lease scenario.
- A 1,000-iteration host ledger acquisition-versus-release race and host ASan passed (`phase510/race.log`, `phase510/race-asan.log`). This checks ledger serialization, not a CUDA lease/destruction race. Earlier Phase 5.7, 5.8 and 5.9 component tests passed against the lease implementation before the final null-pointer guard (`phase510/phase57-regression.log`, `phase510/phase58-regression.log`, `phase510/phase59-regression.log`). Existing host lifecycle/scheduler checks passed on final source (`phase510/host-regression.log`).
- Reproduce the final host, host-ASan, real-CUDA lease and injected attention tests using `tests/inference_server/phase510_run.sh`; the script checks for unverified GPU compute processes before GPU tests. Device event query, actual synchronization failure, cancellation before or after submission, multiple concurrent leases, session shutdown with leases and real gateway shutdown remain untested.
- Compute Sanitizer startup exited 13 because its injection library was not found (`phase510/compute-sanitizer.log`); GPU sanitizer is BLOCKED. No hardware-failure validation is claimed.
- The original gateway binary was not overwritten. The first isolated gateway `/tmp/neurx-phase510-build/neurx_serve` was built before a final null-pointer guard; final binary is `/tmp/neurx-phase510-final/neurx_serve`. Final build command and source hashes around the build are in `phase510/production-final-build.log`, `phase510/final-source-before.sha256` and `phase510/final-source-after.sha256`. All builds include uncommitted work based on HEAD; they are not claimed to correspond to HEAD alone. No new commit was created.
- The final isolated binary SHA-256 is `a83e64ac36f1958fe50a8a46a555145afacfeebfd4a5ace72c27d7f999c14d57` (`phase510/final-binaries.sha256`). One real Qwen3.6 image request through that binary returned HTTP 200 with a nonempty token (`phase510/multimodal-final-probe.log`, `phase510/multimodal-final-server.log`). The gateway image path supplies mRoPE positions. This is one scoped inference, not repeated numerical or lifecycle acceptance. GPU usage was 502 MiB before and after; snapshots do not prove leak freedom.

## Acceptance criteria

| Criterion | Status | Evidence and gap |
| --- | --- | --- |
| Resource-use leases implemented | BLOCKED | One noncopyable mRoPE lease exists; simultaneous consumers, complete state model and identities are missing. |
| Resource generations implemented | BLOCKED | Ledger IDs provide process-local generations and wrap protection; actual allocator address-reuse test and complete session integration are missing. |
| Concurrent consumers tracked | BLOCKED | Phase 5.9 metadata dependency sets support multiple streams; the new lease permits only one active consumer. |
| Lease acquisition enforced before GPU submission | BLOCKED | Scoped mRoPE callbacks only; raw pointers and public legacy paths can bypass it. |
| Actual consumer streams captured | BLOCKED | mRoPE wrapper captures its stream 0; other production accesses are not integrated. |
| Completion events recorded at execution boundaries | BLOCKED | Scoped lease records and synchronizes its own event; other production paths bypass it. |
| Event creation and recording failures quarantine resources | BLOCKED | Simulated mRoPE component failures pass; full production failure matrix remains untested. |
| Abandoned leases cannot result in premature release | BLOCKED | Scoped real-CUDA component abandonment passes; concurrent and model-wide cases unproven. |
| Stale handles rejected | BLOCKED | Scoped synthetic address re-registration test passed; actual address reuse and all handles untested. |
| Release-versus-acquisition races are safe | BLOCKED | Host ledger race passed; real CUDA lease and shutdown race untested. |
| mRoPE production integration passes | BLOCKED | Component regressions and one real image inference pass; multi-consumer, failure and full runtime coverage incomplete. |
| Production execution-boundary audit completed | BLOCKED | Source-level audit produced; opaque and all dynamic paths are not exhaustively proven. |
| Remaining bypasses explicitly documented | PASS | Known raw-pointer, public completion API and unmanaged subsystem bypasses documented in audit. |
| Existing attention and inference regressions pass | BLOCKED | Scoped Phase 5.7–5.9 checks and one image inference passed; comprehensive existing suite and persistent attention tests were not run. |

Model, persistent attention and KV cache, MoE, vision, request cancellation, scheduler/worker and gateway shutdown are not migrated. Event query failure, real synchronization failure, cancellation before/after submission, multiple actual concurrent leases, and session shutdown with outstanding leases are NOT TESTED. No actual hardware fault, process recovery, or in-process recovery is claimed.
