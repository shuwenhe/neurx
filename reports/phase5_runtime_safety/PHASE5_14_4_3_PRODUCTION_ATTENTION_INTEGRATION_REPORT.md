# Phase 5.14.4.3 — production attention transactions

**Status: PARTIAL; production acceptance BLOCKED.** Production attention now submits individual operations through the existing grouped transaction API. The small numerical fixture and scoped lifecycle checks pass. Deterministic pending-producer ordering, the requested failure/race matrix, pending reset/destruction, cancellation and full inference acceptance are not established. This is not a production-readiness claim.

## Provenance

HEAD `7543e1c58e507e3dcf0bfa4dfefc8295c742458b`. The pre-existing dirty working tree and untracked evidence were preserved. `phase51443_evidence/baseline-status.txt`, `baseline.diff`, `baseline-hashes.txt`, `final-status.txt`, `final.diff`, `final-hashes.txt`, `build.sh`, `build.log`, `nvcc.txt`, `gpu-before.txt` and `gpu-after.txt` capture the local baseline, tracked diff, selected source hashes, expanded build command, compiler and GPU state. Status inventories untracked paths but these files are not a complete immutable archive of all untracked inputs and external toolchain dependencies.

Installed gateway SHA-256 before/after: `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`. Isolated build command: `bash reports/phase5_runtime_safety/phase51443_evidence/build.sh` (expanded from `make -n build-openai-gateway`, with the output directory changed to `/tmp/neurx-phase51443-gateway`). Isolated gateway SHA-256 `911e5e024639d7d989ff749d804455de8cdb8aa63d833a7c526f17ff3d7b9d75`. Final attention source SHA-256 `c432eb2e97755e6b49d3229b60bba020ed0cfcd0e2f18b749af6f3c0152b950c`. GPU: RTX 4060 Ti, driver 580.196.07; graphical workloads were left running. The guarded inference probes independently verify GPU processes and at least 13,824 MiB free before launch.

## Allocation and operation inventory

`FullAttentionSession::Impl` owns 16 individually registered, unique ledger IDs: six weights `wq,wk,wv,wo,qn,kn`; cache `keys,values`; and workspace `x,qg,q,gate,k,v,att,out`. Each registration has its base address, session owner and CUDA device; IDs distinguish allocation generations. Per-forward mRoPE positions use a separately registered temporary ID and the same owner. IDs and addresses are validated at transaction reservation. Registration failure after cudaMalloc retains the raw allocation without a complete ledger record: this remains an ownership gap. Initialization uses single-allocation `CudaResourceUse` leases. Destructor release requires ledger completion, and quarantined sessions are retained. `reset` serializes with forward using the session mutex and currently performs device-wide synchronization; concurrent destruction of the host object with an active method is not established safe.

The inspected attention launch arguments pass the transaction's stream, presently stream 0. H2D/D2D/D2H synchronous copies also use the default stream behavior. Every listed forward operation now acquires a separate transaction, inserts waits for all published conflicting predecessors, submits only after preparation, and records and publishes per-allocation completion events. All transactions are retained until completion at the forward boundary. Every row depends on prior incomplete conflicting reads/writes of its participating allocations; read/read needs no wait. Completion is a CUDA event per participating allocation, verified via `cudaEventSynchronize` before ledger completion. The existing `cudaDeviceSynchronize` remains before readback, so this change has not eliminated global synchronization. Callbacks execute under a ledger mutex and can retain raw pointers or violate declared modes/stream; the API does not enforce these properties mechanically.

| Operation | Reads | Writes | Stream |
|---|---|---|---|
| Position upload | host time, height, width | positions | 0 |
| Input upload | host input | x | 0 |
| Q/K/V linear | x, wq/wk/wv | qg/k/v respectively | 0 |
| Q/gate normalization | qg, qn | q, gate | 0 |
| K normalization | kn | k (read-modify-write) | 0 |
| Q/K rotary | positions when mRoPE | q/k (read-modify-write) | 0 |
| KV cache copies | k, v | keys, values at current position | 0 |
| Gated attention | q, gate, keys, values | att | 0 |
| Output projection | att, wo | out | 0 |
| Output/trace readbacks | out; optionally q, k, v, att | host result | 0 |

Prefill and decode use this same graph with position and row count; reset changes the host cache length after synchronization rather than issuing a cache kernel. Explicit modes and operand lists are in `backend/platform/cuda/hybrid_attention_cuda.cu`. No claim is made about other CUDA subsystems or compiler-generated/library internal accesses.

## Tests and results

| Check | Result and evidence |
|---|---|
| Production-path transaction injection | PASS: `phase51443_attention_transaction_failure.cu` simulates an event-record failure after submission and checks session quarantine, all 16 outstanding allocations and a live CUDA pointer after destruction; `failure.log`. Before integration the numerical fixture still completed with the same injection (`red.txt`), demonstrating the old attention path ignored the group injection. The injected fault is not a hardware failure. |
| Normal attention lifecycle | PASS: 16 registrations, two sequential forwards, reset, another forward and release; `attention.log`. This does not hold work pending across reset/destruction. |
| Numerics | PASS: `numerics.txt` bitwise matches saved Phase 5.14.2 `numerics-after.txt` using `cmp`. Fixture covers one-token mRoPE prefill, one-token decode and output/Q/K/V/attention traces. Multi-token prefill/decode and full model numerical correctness NOT TESTED. |
| Phase 5.10, including host ASan | PASS: `phase510.log` |
| Phase 5.11 | PASS after updating its exact position lease count from two to three to account for the newly tracked upload and two readers; `phase511-final.log`. Initial `phase511.log` stopped at its GPU admission check because the diagnostic process was running; retry `phase511-retry.log` failed the obsolete two-lease assertion. |
| Pending producer | FAIL / BLOCKED: the prior bounded host-callback gate test still exits 2; `gate-diagnostic.log` shows writer record, transaction construction and submission returned before the failed gate check, but contains no timestamps and does not isolate the delay. The gate is not a device-side gate. No assertion was weakened; the required deterministic device-side test and cross-stream ordering proof remain outstanding. |
| TSan | BLOCKED: exit 66, unexpected memory mapping, `tsan.log` and `tsan.exit`; no supported race result. |
| Compute Sanitizer | BLOCKED: exit 255 before first instrumented API, `sanitizer.log` and `sanitizer.exit`; no instrumented memory result. |
| First/middle/final registration failures; first/later wait failures; concurrent quarantine/completion; stale generation in actual production path | NOT TESTED in this phase. Prior isolated transaction tests are not production-path proof. |
| Pending readers/writers during reset or destruction, partial preparation and repeated destruction | NOT TESTED; BLOCKED. |
| Cancellation, disconnect, scheduler/gateway shutdown, SSE, fresh-process recovery | NOT TESTED; BLOCKED. Cancellation was not integrated. |

Commands: `nvcc -std=c++17 --fmad=false -DNEURX_TEST_FAILURE_INJECTION tests/inference_server/phase5142_attention_numerics.cu backend/platform/cuda/hybrid_attention_cuda.cu -o /tmp/phase51443-numerics`, execute and compare with `cmp`; the attention and failure tests use the same command with their corresponding `.cu` and output path. `bash tests/inference_server/phase510_run.sh` and `bash tests/inference_server/phase511_run.sh` run their documented host/GPU checks. The gate diagnostic used `nvcc -std=c++17 -Xcompiler=-pthread tests/inference_server/phase51443_gate_diagnostic.cu -o /tmp/phase51443-gate` and `timeout 25 /tmp/phase51443-gate`. TSan used `g++ -std=c++17 -g -pthread -fsanitize=thread -no-pie tests/inference_server/phase510_lease_race_test.cpp -o /tmp/phase51443-tsan`; Compute Sanitizer used `timeout 30 compute-sanitizer --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 reports/phase5_runtime_safety/phase512.kATmqkqs/sanitizer-probe/probe`.

## Remaining risk

The transaction implementation retains ledger lease/event history and may accumulate significant per-operation records; bounded memory and performance are not established. Preparation/publication fault coverage, error cleanup of unregistered event handles, event races, pointers escaping callbacks, and the global ledger mutex around CUDA callbacks remain open. Completion of a host cancellation does not prove GPU completion. Broader model allocations, shutdown and fresh-process recovery were not validated. No acceptance criterion depending on these gaps can be marked PASS.

## Isolated gateway inference

Image smoke: PASS on the exact isolated binary; guarded probe returned HTTP 200, one generated token and clean gateway exit (`image.log`, `image-server.log`, `image.exit`). This is a smoke check, not a numerical comparison. Command: `python3 tests/inference_server/phase59_multimodal_probe.py /tmp/neurx-phase51443-gateway/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase51443_evidence/image-server.log`. The first text invocation omitted the probe's required image-path argument and failed before gateway launch (`text.log`, `text.exit`); the corrected attempt is recorded separately in `text-retry.log`, `text-retry.exit`, and `text-server.log`. The text probe is `python3 reports/phase5_runtime_safety/phase51442_evidence/text-probe.py /tmp/neurx-phase51443-gateway/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase51443_evidence/text-server.log`. Neither one-token smoke constitutes sequential multi-token or full-model numerical acceptance.

The corrected text smoke **PASS**: HTTP 200, one generated token, clean process exit; `text-retry.exit` is 0. Exact-binary image and text smoke both passed, but SSE, multi-token decode, cancellation, full functional correctness and the complete exact-binary acceptance suite remain BLOCKED or NOT TESTED.
