# Phase 5.14.4.1 — event ownership and cross-stream dependencies

**Status: PARTIAL; acceptance BLOCKED.** Strict read/write leases can now enqueue CUDA stream waits for recorded conflicting predecessors. This is a bounded implementation, not proof of all event races, multi-allocation atomicity, attention concurrency or production readiness.

## Baseline and provenance

The interrupted Phase 5.14.4 work was present at actual HEAD `7543e1c58e507e3dcf0bfa4dfefc8295c742458b`; the earlier phase's read/write admission and attention changes were uncommitted and preserved. `phase51441_evidence/baseline-status.txt`, `baseline.diff`, `baseline-hashes.txt`, and `gpu-before.txt` record the pre-change state. `final.diff`, `final-hashes.txt`, `nvcc.txt`, `build-final.sh` and `build-final.log` record selected final sources and expanded isolated build. These are not a complete immutable manifest of every untracked source or external dependency. The installed gateway's SHA-256 was `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385` before and after testing.

## Event state and locking

A `CudaAllocationLedger::OwnedEvent` is reference counted and carries the allocation generation/ID, producer lease ID, CUDA device, event handle, a per-event mutex and states `CREATED`, `PUBLISHED`, `COMPLETED`, `FAILED`. A lease creates one event and does not re-record it. Successful `cudaEventRecord` precedes publication via the ledger. Under the ledger mutex, a new strict consumer gathers shared references to published conflicting predecessor events and reserves its own lease. The ledger mutex is then released. For each pinned predecessor, the new consumer locks that event, checks device and state, and either inserts `cudaStreamWaitEvent` for `PUBLISHED`, skips it for `COMPLETED`, or fails closed. A conflicting predecessor whose event has not been published is rejected, not waited on.

The producer calls `cudaEventSynchronize` without the global ledger lock, then takes the per-event lock to destroy the handle and mark the event completed; dependency registration holds the same event lock while enqueueing a wait. Thus destruction cannot overlap an in-progress host wait-registration call; a pinned record observed after successful completion no longer needs its destroyed handle. A sync/destroy failure marks the event failed and quarantines the allocation. The ledger still controls allocation release until all lease IDs have independently finished. A lease or publication failure retains uncertain objects; entries and event records are retained in ledger history, so bounded memory usage is not established.

The installed CUDA 12.0 header (`/usr/include/cuda_runtime_api.h`, `cudaEventRecord`, `cudaStreamWaitEvent`, `cudaEventDestroy`) states that waits capture the event's most recently recorded work, that an unrecorded event represents no work, and that destruction of an incomplete event defers its associated resource cleanup. This implementation does not use an event before successful record publication or intentionally re-record events. CUDA error propagation and device/context behavior under real faults remain unproven. Existing grouped submissions and release callbacks can still hold the **global** ledger mutex across CUDA calls; the new wait registration and event synchronization do not. The requirement to avoid all potentially blocking CUDA calls under that mutex remains unmet.

## Dependency model and attention integration

For explicitly declared modes, read/read requires no dependency; read after write, write after read, and write after write gather all incomplete conflicting predecessors whose events are published. Each resulting CUDA stream waits on those events before the new callback may submit work. The new consumer is reserved before the waits, so subsequent conflicting acquisitions cannot bypass it if its event is not yet recorded. The prior legacy `UNSPECIFIED` mode is not automatically ordered with strict modes and conflicts fail closed. Mode declarations are not enforced against what a callback actually does, and callbacks may retain or capture raw pointers.

Existing attention leases now declare conservative `WRITE` access for the 16 persistent buffers. Its grouped operations remain on the default stream and use one coarse lease per allocation per forward; reset is mutex serialized, and normal execution still includes `cudaDeviceSynchronize`. Therefore the new event mechanism is available to those strict leases but independent attention consumer leases and concurrent KV readers/writers are **not** integrated or validated. Multi-allocation acquisition/dependency insertion is not a single atomic transaction, and a failure across multiple allocations is not proven to quarantine every participant. There is no pending-work session destruction protocol or cancellation integration.

## CUDA tests and failure evidence

| Test | Result | Evidence |
| --- | --- | --- |
| Pre-change recorded writer -> reader acquisition | FAIL as expected: conflict rejected | `phase51441_evidence/red.log` |
| Writer -> reader automatic stream wait | PASS, scoped real-CUDA value check | `auto-final.log` |
| Writer -> reader -> writer across three streams | PASS, scoped real-CUDA values and early-release denial | `chain-final.log` |
| Two readers -> writer across three streams | PASS, scoped real-CUDA values | `readers-final.log` |
| Event completion racing with new dependency acquisition | PASS, 40 host-thread races with checked device values | `race-final.log`; scheduling is not deterministic |
| Simulated failure after one inserted wait | PASS: allocation quarantined and still device memory | `partial-final.log`; not a hardware failure, and this is one allocation, not a multi-allocation transaction |
| Phase 5.10, 5.11, host ASan | PASS | `phase510-final.log`, `phase511-final.log` |
| Phase 5.14.1 session/KV and Phase 5.14.3 group, Phase 5.14.2 event boundary | PASS | `attention.log`, `group.log`, `record.log` |
| Attention numerical fixture | PASS, exact match to saved Phase 5.14.2 mRoPE-prefill/decode traces | `numerics-final.txt` compared to `phase5142_evidence/numerics-after.txt` |
| TSan | BLOCKED, exit 66 unexpected mapping | `tsan.log`, `tsan-exit.txt` |
| Compute Sanitizer | NOT TESTED in this phase; previous probe BLOCKED before first instrumented API | `phase5143_evidence/sanitizer.log` |
| Event creation/record/sync real failures, event destruction race deterministically gated, multi-allocation partial failure, reset/destruction with pending consumers | NOT TESTED | Required acceptance remains blocked |

The initial attempt to gate a CUDA stream with a host callback timed out after 20 seconds and was stopped; it did not provide valid test evidence. The replacement tests use actual kernels/events and assert outputs, but do not deterministically hold the producer pending, and thus cannot establish all ordering or destruction race cases. No actual GPU hardware fault was injected. New tests compile with `nvcc -std=c++17` against their `.cu` files; the race test additionally uses `-Xcompiler=-pthread`, and the partial-wait simulation uses `-DNEURX_TEST_FAILURE_INJECTION`. Existing regression commands are `bash tests/inference_server/phase510_run.sh` and `bash tests/inference_server/phase511_run.sh`. The numerical command is `nvcc -std=c++17 --fmad=false tests/inference_server/phase5142_attention_numerics.cu backend/platform/cuda/hybrid_attention_cuda.cu -o /tmp/phase51441-numerics-final`, followed by execution and `cmp` against the saved fixture.

## Remaining blockers

Deterministic event publication/destruction races and actual in-flight dependencies, event failure paths, multi-allocation atomicity, non-reentrant scoped pointers, pending reset/destruction, cancellation, removing global/device synchronization, full provenance, performance and full-model correctness remain outstanding. Completion of this scoped test set is not subsystem or production acceptance.

The final gateway build ran `bash reports/phase5_runtime_safety/phase51441_evidence/build-final.sh`. The image command was `python3 tests/inference_server/phase59_multimodal_probe.py /tmp/neurx-phase51441-final/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase51441_evidence/image-server.log`; the saved `text-probe.py` used the same binary and model with `text-server.log`. The probes ran sequentially after checking GPU processes and free memory. The sanitizer retry used `timeout 30 compute-sanitizer --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 reports/phase5_runtime_safety/phase512.kATmqkqs/sanitizer-probe/probe`.
