# Phase 5.14.3 — scoped attention submission

**Status: PARTIAL; acceptance BLOCKED.** This phase adds atomic validation of groups of existing leases and moves attention kernel/copy operands into synchronous host-side scoped submission callbacks. It does not implement independent per-kernel leases, automatic cross-stream read/write hazard ordering, concurrent destruction, or cancellation integration. It does not establish NeurX production readiness.

## Baseline and provenance

HEAD `057d3b19022ac9ad5e553dd758aa1fd2458f067c`. Phase 5.14–5.14.2 tracked/untracked changes were present and preserved. `phase5143_evidence/baseline-status.txt`, `baseline.diff`, `baseline-hashes.txt` and `gpu-before.txt` capture the initial state; `final.diff` and `final-hashes.txt` capture the tracked final diff and selected hashes. This is not a complete immutable source/dependency manifest. Installed gateway SHA-256 before and after: `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`.

## Pointer escape audit and allocation dependency matrix

The 16 persistent pointers remain stored as fields of `FullAttentionSession::Impl` and in its allocation vector. They are published internally by `alloc` only after ledger registration, and passed as identities to `use_of` and `record_last`. These uses are **event tracked but still raw-pointer-bearing**. The following device accesses are now made through group callbacks that receive resolved pointer arrays, on the common lease stream:

| Operation | Allocations and access |
| --- | --- |
| Input upload | `x` W |
| Q/K/V projection | `x`, respective `wq`/`wk`/`wv` R; `qg`/`k`/`v` W |
| Normalization | `qg`, `qn` R; `q`, `gate` W; `k` R/W, `kn` R |
| Text rotary | `q` or `k` R/W |
| mRoPE | `q`/`k` R/W and `positions` R, each operation grouped with its own positions lease |
| KV writes | `k`/`v` R; `keys`/`values` W |
| Gated attention | `q`, `gate`, `keys`, `values` R; `att` W |
| Output projection | `att`, `wo` R; `out` W |
| Output and optional trace copies | `out`, optionally `q`, `k`, `v`, `att` R |
| Weight initialization | corresponding weight W through single-allocation scoped callback |

The grouped kernel launches use the lease stream supplied to the callback. Current production attention uses stream 0; its existing final-use events and session mutex define the serialized forward/reset boundary. Host-to-device mRoPE uploads remain in their existing single-allocation scoped callback. Device-to-host helper `read` receives a pointer only inside a group callback, but its raw-pointer parameter remains a source-level trust boundary. Allocation, identity lookup, event tracking and ledger-mediated destructor release retain raw pointers. Scoped callbacks can retain pointers, capture omitted pointers, launch on another stream, or initiate asynchronous work whose host storage does not survive; C++ cannot prevent this. These are **potentially escaping / unverified** boundaries, not mechanically sealed interfaces. External CUDA library internals are outside this audit.

## Mechanism and limitations

`CudaResourceUse::submit_group` requires a nonempty set of distinct allocation IDs with matching ledger, device and stream and live lease objects. The ledger validates all IDs, owners, lease IDs and streams under one mutex before running the host submission callback. A callback exception quarantines all participants while the ledger mutex is held, before a concurrent release can enter; a ledger denial also causes the wrapper to quarantine participants; event recording and completion remain the existing per-allocation lease protocol. There is one lease per allocation per forward, and all relevant same-stream operations submit under it. No per-kernel CUDA event synchronization was added.

The callback runs under the ledger-wide mutex, so it must not call another ledger submission and may serialize other host submissions, especially where the existing synchronous CUDA copies are performed. This mechanism does not identify read versus write, prevent conflicting active cross-stream accesses, insert producer/consumer events, or prevent pointer escape. The separate cross-stream test explicitly inserts a CUDA event/wait; that ordering is supplied by the test, not inferred by the group API. C++ object destruction concurrent with a method call is not safe by construction. Quarantined session allocations remain retained through process teardown. Registration failure following cudaMalloc still retains an unregistered allocation and lacks authoritative metadata. Cancellation is not connected to GPU leases.

## Tests

| Check | Status | Evidence |
| --- | --- | --- |
| New atomic group API before implementation | FAIL to compile as expected | `phase5143_evidence/red.log` |
| Real-CUDA group write, early-release denial, verified release | PASS | `group-final.log` |
| Simulated submission exception quarantines both actual device allocations; duplicate allocation rejected | PASS | `group-final.log`; this is a simulated host exception, not a hardware fault |
| Concurrent release during simulated submission exception | PASS, scoped test | `quarantine-race.log`; release was denied and the allocation remained device memory; it does not exercise concurrent completion |
| Explicit producer CUDA event / stream wait, second-stream consumer, early-release denial | PASS | `stream-final.log`; ordering is caller-supplied |
| Phase 5.14.1 sequential KV and normal release | PASS | `attention-final.log` |
| Phase 5.10 and 5.11 CUDA regressions and host ASan | PASS | `phase510-final.log`, `phase511-final.log`; general ledger tests are not attention multistream proof |
| Phase 5.14.2 event boundary regression | PASS | `record-final.log` |
| Attention numerical fixture | PASS, bit-identical hexadecimal traces to Phase 5.14.2 for small mRoPE prefill and decode | `numerics-final.txt` compared to `phase5142_evidence/numerics-after.txt` |
| TSan with `-no-pie` | BLOCKED, exit 66 | `tsan.log`, `tsan-exit.txt` |
| Compute Sanitizer | BLOCKED, exit 255 before first instrumented CUDA API | `sanitizer.log`, `sanitizer-exit.txt` |
| Registration, event sync, cross-stream dependency failure and concurrent quarantine injections | NOT TESTED | Uncertain completion remains a blocker |
| Session destruction/reset while genuinely pending, request cancellation and client disconnect | NOT TESTED | No safety claim |
| Isolated final gateway build | PASS | `build-final.sh`, `build-final.log`, `gateway-final.sha256` |
| Final binary Qwen3.6 inference | BLOCKED | `image-final.log`: guard found 13,656 MiB free, below its 13,824 MiB threshold; text test was not launched |
| Earlier binary Qwen3.6 text/image smoke | PASS | `image.log`, `text.log`: one token each; binary predates the final group-exception race fix |
| SSE, full-model numerical comparison, TTFT, throughput | NOT TESTED | No full functional or performance claim |

Group and cross-stream tests compiled with `nvcc -std=c++17 tests/inference_server/phase5143_group_access.cu -o /tmp/phase5143-group` and `nvcc -std=c++17 tests/inference_server/phase5143_stream_dependency.cu -o /tmp/phase5143-stream`, then executed. Existing checks ran `bash tests/inference_server/phase510_run.sh`, `bash tests/inference_server/phase511_run.sh`, `nvcc -std=c++17 tests/inference_server/phase5142_record_boundary.cu -o /tmp/phase5143-record`, and `nvcc -std=c++17 --fmad=false tests/inference_server/phase5142_attention_numerics.cu backend/platform/cuda/hybrid_attention_cuda.cu -o /tmp/phase5143-numerics`, followed by execution and `cmp` against the saved Phase 5.14.2 trace. TSan used `g++ -std=c++17 -g -pthread -fsanitize=thread -no-pie tests/inference_server/phase510_lease_race_test.cpp -o /tmp/phase5143-tsan` and execution.

## Outstanding gates

Enforced read/write dependencies, independent per-consumer leases, complete failure quarantine, pending-work lifetime and reset, cancellation/client disconnect, full regression and performance testing, sanitizer instrumentation, and full source provenance remain blocked or untested. Other model subsystems remain outside scope.

The final isolated build command was `bash reports/phase5_runtime_safety/phase5143_evidence/build-final.sh`; its binary SHA-256 is `b392f2807103c0a2b67a6c42229487ab9503d0f4be20ea98953c62f2fdf480df`. Its guarded image probe was attempted with `python3 tests/inference_server/phase59_multimodal_probe.py /tmp/neurx-phase5143-final/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase5143_evidence/image-final-server.log`; it stopped before starting the gateway because the GPU memory guard failed. Earlier image and text probes passed on binary SHA-256 `381b3892d7489d3378444fa15a2181103033223d3a18a0d8aa22eda29441e670`, which predates the final ledger race fix. The final CUDA component tests and trace comparison were rerun after that fix. Compute Sanitizer was retried with `timeout 30 compute-sanitizer --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 reports/phase5_runtime_safety/phase512.kATmqkqs/sanitizer-probe/probe`.
