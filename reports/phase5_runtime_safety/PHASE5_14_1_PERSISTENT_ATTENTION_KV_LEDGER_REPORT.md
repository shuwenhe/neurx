# Phase 5.14.1 — persistent attention/KV ledger integration

**Status: PARTIAL; acceptance BLOCKED.** Persistent allocations in `FullAttentionSession` now enter the ledger and normal serialized forwards hold completion-backed leases, but the requested independent consumer and failure matrix, full inference regression and full provenance are not established. This is not a NeurX production acceptance.

## Baseline

Actual HEAD was `057d3b19022ac9ad5e553dd758aa1fd2458f067c`; it differs from Phase 5.14's recorded HEAD. The pre-existing tracked attention changes and untracked Phase 5.14 artifacts were preserved. Evidence directory `phase5141_evidence/` contains pre-change status, tracked diff, selected hashes, GPU snapshot and compiler version, plus final tracked diff and selected hashes. The untracked source contents are not comprehensively archived, so full reproducibility provenance remains BLOCKED. Installed gateway before and after: SHA-256 `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`.

## Ownership and behavior

The six weights (`wq`, `wk`, `wv`, `wo`, `qn`, `kn`), KV storage (`keys`, `values`), and eight workspaces (`x`, `qg`, `q`, `gate`, `k`, `v`, `att`, `out`) now use one allocation helper: each successful CUDA allocation is registered before being returned, with a ledger-generated ID, the owning session's address, captured device and byte count. The ID acts as the allocation generation. Registration failure retains the raw pointer without publishing it; because registration failed, this retained pointer is not itself recorded by the ledger, which is a remaining ownership-information gap. Bookkeeping failure after registration quarantines the ID. A real event-backed empty use establishes completed state for never-used buffers, and weight uploads receive event-backed leases.

A forward acquires one lease on every persistent allocation before submitting work and finishes those leases after the default-stream computation, synchronization, readbacks and mRoPE cleanup. The existing session mutex serializes forwards and reset; KV ownership stays with the session, not the request. Normal destructor calls `cudaFree` only through ledger release for completed entries; failed or denied release is logged and quarantined, and failures of device selection cause quarantine. A CUDA or other exceptional forward conservatively quarantines the session allocations, and constructor exceptions quarantine registered partial allocations and retain the partial owner. This remains process-lifetime retention on uncertainty. `cuda_resource_use.cuh` now permits the existing mRoPE-specific test hooks to be disabled for persistent leases, preserving their intended scope.

These are **coarse per-forward allocation leases**, not independently tracked kernel consumers: CUDA operations still use raw pointers outside the scoped callback; the implementation relies on the session mutex, default-stream behavior and explicit synchronization. The ledger does not enforce read/write hazards across arbitrary independently acquired leases, and session destruction concurrent with a method call is not made safe by C++ object lifetime rules. Owner identity is a session address, not a separately minted lifetime token. These trust boundaries and limitations block the requested full contract and safe arbitrary multistream reuse. Reset with a genuinely outstanding external consumer and pending-work destruction were not demonstrated. Leases and event creation/synchronization per buffer add overhead; performance is not measured.

## Tests

| Check | Result | Evidence |
| --- | --- | --- |
| New real-CUDA test before implementation | FAIL as expected: persistent weight not registered | `phase5141_evidence/red.log` |
| New real-CUDA test after implementation | PASS: 16 outstanding registrations; two sequential forwards, reset and another forward; zero outstanding on normal destruction, selected weight no longer device allocation | `attention-count.log` |
| Existing Phase 5.10 CUDA lease, stale generation and simulated mRoPE event failure checks | PASS on rerun | `phase510-rerun.log`; initial run `phase510.log` failed because mRoPE injection triggered on the new persistent leases, fixed by scoping the hook |
| Existing Phase 5.11 independent multistream ledger and mRoPE lease checks | PASS | `phase511-final.log`; this tests the ledger/mRoPE, not independent attention/KV consumers |
| Prior real-CUDA constructor retention tests | PASS | Outputs observed during execution; not retained as individual fresh log files |
| Host ledger race under ASan | PASS within Phase 5.10 and 5.11 scripts | logs above |
| Host ledger race under TSan | BLOCKED, exit 66, unexpected memory mapping | `tsan.log`, `tsan-exit.txt` |
| Compute Sanitizer minimal probe | BLOCKED, exit 255 before first instrumented API call | `sanitizer.log`, `sanitizer-exit.txt` |
| Persistent registration failure, persistent event creation/record/sync failure, pending session destruction, KV reset with outstanding use | NOT TESTED | No claim of failure-matrix completion |
| Real Qwen3.6 text and image requests over HTTP | PASS, scoped one-token smoke checks | `text-probe.log`, `multimodal-probe.log`; both returned HTTP 200 with nonempty output on the isolated gateway |
| Numerical comparison, SSE, cancellation and full historical regressions | NOT TESTED | No broader correctness or performance claim |

The new component test command is `nvcc -std=c++17 --fmad=false -DNEURX_TEST_FAILURE_INJECTION tests/inference_server/phase5141_attention_ledger.cu backend/platform/cuda/hybrid_attention_cuda.cu -o /tmp/phase5141-attention-final` followed by that executable. Existing script commands are `bash tests/inference_server/phase510_run.sh` and `bash tests/inference_server/phase511_run.sh`; logs preserve their outputs and temporary executable hashes. The prior event failure tests simulate failures; no genuine CUDA or hardware fault was induced. Compute Sanitizer did not execute an instrumented CUDA API call.

## Remaining gates

Independent per-consumer completion and hazard enforcement; complete fail-closed registration and ownership on bookkeeping failure; actual pending-work reset/destruction; request/cancellation integration; full checkpoint inference regression and numerical comparisons; full source/binary provenance; performance measurements; and the unrun failure injections remain required. Even if addressed, other model subsystems remain outside this phase.

## Isolated gateway build

`bash reports/phase5_runtime_safety/phase5141_evidence/build-final.sh` completed with exit 0; the script is the expanded production make target with outputs redirected to `/tmp/neurx-phase5141-final`. Full compiler output is in `build-final2.log`. Gateway SHA-256: `621304f2c115e392e149aebf0408ea1a8d925429115ac3fa4fabf1044a6fbf00`. This build includes the dirty source and selected source hashes are in `final-hashes.txt`; a full source manifest remains absent.

The image command was `python3 tests/inference_server/phase59_multimodal_probe.py /tmp/neurx-phase5141-final/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase5141_evidence/multimodal-server.log`; the text probe uses the same arguments and the saved `phase5141_evidence/text-probe.py`. Each checked other GPU compute processes and free memory before launch, returned a single token, and exited cleanly. No output comparison to an established numerical baseline was performed.
