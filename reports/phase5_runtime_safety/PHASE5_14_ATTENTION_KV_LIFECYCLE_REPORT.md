# Phase 5.14 attention and KV lifecycle — partial execution

**BLOCKED: attention and KV allocations have not been migrated to the authoritative ledger.** This report records a scoped implementation and test, not acceptance of this phase or NeurX production. The requested complete lifecycle contract, multi-stream testing, inference and gateway regressions remain outstanding.

## Baseline and provenance

HEAD was `9aaa4a3ca4f02744c2bfee441101b5a564b7b1c2`. Existing tracked and untracked work was preserved. `phase514_evidence/baseline-status.txt`, `baseline-tracked.diff` and `baseline-hashes.txt` capture the pre-implementation tracked state and selected hashes; untracked file contents are not captured completely, so provenance is incomplete. The prior baseline and Phase 5.13 audit are in `P0_LIFECYCLE_BASELINE_20261222.md` and `PHASE5_13_ALLOCATION_LIFECYCLE_AUDIT.md`. The installed gateway hash before and after is `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`. Compiler and GPU snapshots are in `phase514_evidence/`.

## Allocation inventory and existing contract

`backend/platform/cuda/hybrid_attention_cuda.cu` constructs six float weight buffers (`wq`, `wk`, `wv`, `wo`, `qn`, `kn`), two float context-sized KV buffers (`keys`, `values`), and eight float chunk-sized workspaces (`x`, `qg`, `q`, `gate`, `k`, `v`, `att`, `out`). All use `Impl::alloc`: device is captured from `cudaGetDevice`, sizes are the allocation count times `sizeof(float)`, and pointers reside in the session-local vector. They have no ledger ID or generation, individual event leases, or authoritative release authority. Exact sizes are derived from `hidden`, query/KV heads, head dimension, context and maximum chunk at construction. The temporary `positions` allocation is `3 * rows * sizeof(int)` and is registered with a ledger ID, the session address as owner, the current session device and separate query/key consumer leases.

Weights are consumed by projections and normalization; `x`, `qg`, `q`, `gate`, `k`, `v`, `att`, and `out` are written/read by the projection, normalization, rotary, attention, output and trace/readback operations at lines 139–176 (line numbers may move). `keys` and `values` are written by device copies and read by gated GQA across successive forwards. The production path uses the default stream, and `cudaDeviceSynchronize` is called before result readback; this global synchronization is not per-consumer ledger evidence. Reset serializes on the session mutex and synchronizes before setting `past=0`; it does not register KV reuse. Normal `Impl` destruction directly frees the vector. The outer session retains its `Impl` on the existing quarantined state. Cancellation and gateway shutdown do not constitute verified completion for these untracked allocations. The temporary positions' two leases use CUDA events, but other operands of those kernels are untracked. The scoped callback permits pointer escape and cannot independently prove all operands were enrolled.

This is a source-level inventory of this implementation, not a validated proof of all reachable CUDA or library-internal allocations. Registration, independent completion, reset/reuse enforcement, stale-generation protection and safe teardown for persistent attention/KV remain **BLOCKED**.

## Implementation and failure analysis

A deterministic test creates a valid first weight followed by an invalid second weight. Before the change, the host exception unwound the partial `Impl` and `cudaPointerGetAttributes` confirmed that its previously allocated device pointer was no longer allocated. After the change, the constructor retains a partial owner with allocations on any exception, including a host exception; this intentionally retains device memory until process teardown. The test-only hook records the first uploaded pointer. The test uses a real CUDA allocation and a host validation error; it does not simulate or induce a device fault. The prior CUDA failure injection test remains distinct and simulates failure after an actual upload.

This containment is not ledger quarantine: it has no authoritative allocation identities or consumer dependencies. It can retain memory on host exceptions even when completion is actually certain. It does not fix direct destructor frees for other paths, registration failure, host staging lifetime, cancellation, reset, concurrent use, or shutdown. The pre-existing CUDA-specific retention helper and other work are preserved.

## Tests and status

| Check | Result | Evidence |
| --- | --- | --- |
| New host-exception constructor test, before fix | FAIL as expected | `phase514_evidence/constructor-red.log` |
| Same real-CUDA test after fix | PASS | `phase514_evidence/constructor-green.log` |
| Existing simulated CUDA constructor-failure regression | PASS | `phase514_evidence/prior-constructor.log` |
| Host ledger 1,000-race test under ASan | PASS | `phase514_evidence/asan.log` |
| Host ledger race under TSan | BLOCKED, exit 66: unexpected memory mapping | `phase514_evidence/tsan.log`, `tsan-exit.txt` |
| Compute Sanitizer | BLOCKED in the preceding fresh probe: target terminated before first instrumented API call | `p0_baseline_20261222/sanitizer.log`; not rerun in this phase |
| Multi-stream attention/KV, event failure, registration failure, pending session destruction and KV reuse | NOT TESTED | No coverage claimed |
| Existing attention suite, real text/multimodal inference, HTTP/SSE and numerical comparison | NOT TESTED | No coverage claimed |

The CUDA tests were compiled with `nvcc -std=c++17 --fmad=false -DNEURX_TEST_FAILURE_INJECTION <test.cu> backend/platform/cuda/hybrid_attention_cuda.cu -o <binary>` and run directly. The sanitizer host tests used `g++ -std=c++17 -g -pthread -fsanitize=address -fno-omit-frame-pointer` or `-fsanitize=thread` on `tests/inference_server/phase510_lease_race_test.cpp`. Test binary and selected source hashes are in `phase514_evidence/final-hashes.txt`. Logs include actual output; a complete immutable source manifest was not produced.

All requested subsystem acceptance criteria remain BLOCKED or NOT TESTED; the constructor containment regression alone cannot establish constructor exception safety across all paths. Opaque CUDA/cuBLAS allocations and all other model subsystems also remain outside the claimed scope.

## Isolated gateway build

`bash reports/phase5_runtime_safety/phase514_evidence/isolated-build.sh` completed with exit 0. The script contains the expanded `make -n build-openai-gateway` commands with the output directory replaced by `/tmp/neurx-phase514-gateway`; compiler output, including warnings, is in `isolated-build.log`. The isolated gateway SHA-256 is `198c02a7fdccc5af1e0e926608b2332aad364e271b223fa2391b532413103e5c`. It was not used for inference or HTTP tests, and the recorded selected hashes and incomplete untracked-source capture do not meet the requested full provenance criterion.
