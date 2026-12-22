# Phase 5.14.4.2 — atomic group preparation and pending work

**Status: PARTIAL; acceptance BLOCKED.** A new grouped transaction path reserves allocations atomically, prepares recorded predecessor waits before calling the user submission, and publishes completion events together. It is not integrated into attention; the pending-producer transaction test did not establish the requested ordering. Reset, session destruction and cancellation with pending work remain unverified.

## Baseline and provenance

Actual HEAD `7543e1c58e507e3dcf0bfa4dfefc8295c742458b`. The prior Phase 5.14.4.1 tracked and untracked work was present and preserved. `phase51442_evidence/baseline-status.txt`, `baseline.diff`, `baseline-hashes.txt`, `gpu-before.txt`, `final.diff`, `final-hashes.txt`, `nvcc.txt` and `build.sh` record the state, selected source hashes, compiler and exact expanded isolated build. They do not include a complete immutable manifest of all untracked inputs and external dependencies. Installed gateway before and after: SHA-256 `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`.

## Transaction architecture and dependency graph

`CudaResourceTransaction` is a new opt-in path in `backend/platform/cuda/cuda_resource_use.cuh`; the prior `CudaResourceUse::submit_group` remains in use by attention. A transaction accepts allocation IDs, owners, base pointers and explicit read/write modes, with one device and stream. Under the ledger mutex, `reserve_group` validates all requested allocations and generations, rejects duplicate or unspecified-mode allocations and unpublished conflicting predecessors, pins shared predecessor event records, and inserts all consumer reservations. Validation happens before reservation; an exception during insertion rolls back reservations that have not been exposed to CUDA. Only after releasing the ledger mutex does the constructor insert per-event stream waits and create completion events. After successful construction, `submit` validates all claims and invokes the callback once, records an event per allocation, and publishes all events under the ledger mutex. `complete` synchronizes and destroys those events and then completes the group in the ledger. Abandonment or an exception after reservation quarantines all participants.

For example, two producer streams writing A and B can publish their events; preparation of `[A:READ, B:READ, C:WRITE]` pins both events and inserts waits on the consumer stream; only then does the callback submit its operation, followed by three event records and group publication. The three-allocation real-CUDA test observes the expected result, but does not force the producers to remain pending.

A wait already queued cannot be rolled back. On simulated failure after an inserted wait the transaction does not invoke the callback and quarantines all reserved allocations; predecessor records remain referenced by the process-lifetime ledger history, and no reclamation of those quarantined resources is attempted in process. CUDA documents that a stream wait captures a recorded event's work. The test does not independently prove all event-reference or stream-reconciliation cases. If event creation or host bookkeeping fails after creating an unregistered CUDA event, the raw event can be retained without a complete ownership record; safe reclamation and bounded retention remain open.

## Lock hierarchy and limits

Reservation and group publication/finish take only the ledger mutex; they make no CUDA calls. Preparation holds at most one predecessor event mutex while inserting a stream wait, after releasing the ledger mutex. Completion synchronizes without the ledger mutex, then locks one event at a time for destruction, releases event locks, and finishes the ledger group. There is no ledger-to-event lock nesting in the new preparation/completion code. However, the existing `submit_group` invokes a caller callback under the global ledger mutex; a reentrant callback can deadlock, and a callback can perform blocking CUDA operations. Existing release callbacks also execute under that mutex. Thus a system-wide absence of lock-order cycles or blocking CUDA calls under the global lock is **not proven**.

The transaction callback still receives raw pointers and a stream and can retain pointers, submit on another stream or use undeclared operands. Modes are caller-declared, not mechanically enforced. The transaction records all events after the callback; a failure after GPU submission quarantines the group, but the complete race matrix, event creation failures and deterministic producer-to-consumer gates remain unverified. Transaction objects are not designed for concurrent method/destructor calls on the same C++ object.

## Tests

| Test | Result | Evidence |
| --- | --- | --- |
| New transaction before implementation | FAIL to compile as expected | `phase51442_evidence/red.log` |
| Two-allocation group submission, early release denial and verified release | PASS, real CUDA | `transaction.log` |
| Stale second allocation and simulated failure after one wait | PASS: callback not invoked; both allocations quarantined and still device allocations after partial wait | `failures.log` |
| Simulated event-record failure after GPU submission | PASS: both allocations quarantined and retained | `record-failure.log`; simulation, not hardware fault |
| Three allocations with independent producer streams | PASS, value assertion on real CUDA | `multi.log`; producers were not deterministically held pending |
| Opposite-order read transactions | PASS, 20 concurrent host-thread iterations on two CUDA streams | `opposite.log`; not exhaustive deadlock proof |
| Pending consumer gate | PASS: host callback entered, second stream query returned not-ready, first lease completed, release denied and pointer remained device memory; gate then opened and release succeeded | `pending.log`; one stream was held pending, not two |
| Pending producer -> grouped consumer | FAIL / NOT PROVEN: the bounded gate expired before the check and the test exited 2 | `pending-dependency.log` (empty); no ordering claim from this test |
| Phase 5.10 and 5.11 and host ASan | PASS | `phase510.log`, `phase511.log` |
| Phase 5.14.4.1 event race; Phase 5.14.1 attention/KV | PASS | `event-race.log`, `attention.log` |
| Small attention numerical fixture | PASS, exact match to saved Phase 5.14.2 mRoPE prefill/decode trace | `numerics.txt` compared with `phase5142_evidence/numerics-after.txt` |
| TSan | BLOCKED, exit 66 unexpected mapping | `tsan.log`, `tsan-exit.txt` |
| Compute Sanitizer | BLOCKED, exit 255 before first instrumented CUDA API | `sanitizer.log`, `sanitizer-exit.txt` |
| Isolated final gateway build | PASS | `build.sh`, `build.log`; SHA-256 `9934c3d4ef75b971531f5982f374861b7bc2d6abd49e3516a77ec3683027d5dd` |
| Final binary Qwen3.6 image and text HTTP | PASS, scoped one-token checks | `image.log`, `text.log`; not full numerical/inference acceptance |
| Two simultaneously held pending streams; pending KV reset/destruction; cancellation and disconnect | NOT TESTED | No safety claim |
| Exhaustive staged failure, quarantine/completion race and shared-predecessor matrix | NOT TESTED | No full atomicity or failure-coverage claim |

The component test commands are `nvcc -std=c++17 tests/inference_server/<name>.cu -o /tmp/<binary>` followed by execution; `phase51442_pending.cu` and `phase51442_opposite_order.cu` use `-Xcompiler=-pthread`, failure tests use `-DNEURX_TEST_FAILURE_INJECTION`, and the two gate tests run under `timeout 25`. The bounded pending gate uses a condition variable with an eight-second fail-safe, not a sleep as evidence. Existing scripts ran as `bash tests/inference_server/phase510_run.sh` and `bash tests/inference_server/phase511_run.sh`. The attention numerical test used `nvcc -std=c++17 --fmad=false tests/inference_server/phase5142_attention_numerics.cu backend/platform/cuda/hybrid_attention_cuda.cu -o /tmp/phase51442-numerics`, execution, then `cmp` with the saved fixture. Actual hardware failure was not induced.

## Attention, reset, destruction and cancellation

Attention was **not migrated** to the new transaction. It still holds one conservative default-stream lease per allocation over a forward, uses the existing scoped group submission path and calls `cudaDeviceSynchronize`. The ordinary sequential-KV regression passes but does not validate concurrent readers, pending reset or destruction. No request cancellation or client-disconnection integration was added or tested. Those acceptance criteria remain blocked.

## Remaining blockers

Pending producer-to-group proof, multiple held consumers, complete fault and lock-race matrix, attention consumer-level migration, reset/destruction, cancellation, pointer-escape reduction, full provenance, sanitizer instrumentation and full numerical/inference regression remain open. The presence of a transaction implementation and isolated component tests is not production acceptance.

The final isolated build command was `bash reports/phase5_runtime_safety/phase51442_evidence/build.sh`. The guarded image probe used `python3 tests/inference_server/phase59_multimodal_probe.py /tmp/neurx-phase51442-gateway/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase51442_evidence/image-server.log`; the saved `text-probe.py` ran afterward using the same binary and model with `text-server.log`. Each checked GPU free memory and processes, returned one token and exited cleanly. The sanitizer retry was `timeout 30 compute-sanitizer --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 reports/phase5_runtime_safety/phase512.kATmqkqs/sanitizer-probe/probe`.
