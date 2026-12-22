# Phase 5.14.2 — attention consumer boundaries

**Status: PARTIAL; acceptance BLOCKED.** This phase records per-allocation last-access events within the existing default-stream attention forward and defers waiting until the end. It does not establish independent attention consumers on arbitrary streams, close raw-pointer trust boundaries, or integrate cancellation. Production acceptance remains blocked.

## Baseline and provenance

HEAD `057d3b19022ac9ad5e553dd758aa1fd2458f067c`; pre-existing uncommitted Phase 5.14/5.14.1 source, tests, reports and artifacts were preserved. `phase5142_evidence/baseline-status.txt`, `baseline.diff`, `baseline-hashes.txt`, and `gpu-before.txt` capture the initial state; `final.diff`, `final-hashes.txt`, `build.sh` and `build.log` record the resulting selected sources and expanded isolated build. This is not a complete immutable manifest of every untracked input or library. The installed gateway SHA-256 before and after testing is `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`.

## Kernel-to-allocation matrix

In `hybrid_attention_cuda.cu`, the following operations use default stream 0: kernel launches omit the stream except the mRoPE callback, whose lease is explicitly created with `nullptr`; copies are synchronous `cudaMemcpy` calls except mRoPE position uploads (`cudaMemcpyAsync` on that same lease stream). The kernel bodies in `gated_attention_kernels.cuh` do not launch additional streams. Within a forward, same-stream order gives the following execution graph:

`input upload -> Q/K/V projections -> Q/K normalization -> Q/K rotary -> K/V cache copies -> gated GQA -> output projection -> readback`.

| Allocation | Access in submission order | Recorded boundary |
| --- | --- | --- |
| `x` | upload W; Q/K/V projections R | after V projection |
| `wq`, `wk`, `wv` | respective projection R | after respective projection |
| `qg`, `qn` | Q projection W (`qg`); Q normalization R | after Q normalization |
| `kn` | K normalization R | after K normalization |
| `q` | normalization W; rotary R/W; GQA R; optional trace read R | after GQA, or after trace read |
| `gate` | Q normalization W; GQA R | after GQA |
| `k`, `v` | projection W; K normalization/rotary R/W; KV copies R; optional trace R | after KV copies, or after trace read |
| `keys`, `values` | KV copies W; GQA R | after GQA |
| `att`, `wo` | GQA W (`att`); output projection R; optional `att` trace R | after projection, or trace for `att` |
| `out` | output projection W; output readback R | after readback |
| mRoPE `positions` | async uploads W; separate Q and K rotary R | existing separate query/key leases, both completed before release |

Allocation identity is the ledger ID registered for each session-owned base pointer, not the pointer address alone. The session address is its owner token and the captured device and byte count are stored at registration. KV reuse and reset are serialized by the session mutex and forward waits for recorded events before return. No cross-stream event dependency is needed in this actual default-stream path; the implementation does not support or validate arbitrary externally submitted streams.

## Changes and limits

`CudaResourceUse::record()` now records and attaches its event without synchronizing. Further submission on that lease is rejected; `complete()` waits for the previously recorded event (or records first for existing callers), destroys it and reports completion to the ledger. Failure or abandonment quarantines. Attention records each persistent buffer's event after its final applicable use and verifies all events before returning; it does not add per-kernel event synchronization. Existing `cudaDeviceSynchronize` remains, as do synchronous host copies and per-allocation events.

This is a **single lease per allocation per forward**, whose event covers all its same-stream consumers through the last use. It is not separately tracked kernel-level consumer identities, nor an atomic multi-operand submission API. Kernel/copy sites still use raw addresses outside scoped lease callbacks; correct operand membership and event placement remain a source-audited trust boundary. The ledger allows multiple leases but does not itself enforce read/write hazard ordering, and concurrent destruction of an object whose method is running is not a valid C++ lifetime protocol. Cancellation has not been joined to this authority. Registration failure after `cudaMalloc` retains an unregistered pointer without authoritative owner information. Constructor exception and uncertain session state retain resources through process teardown; not all failure-injection paths were exercised.

## Tests

| Test | Result | Evidence |
| --- | --- | --- |
| Deferred record API before implementation | FAIL to compile as expected | `phase5142_evidence/red.log` |
| Real CUDA recorded lease rejects early release and later submission, then releases after completion | PASS | `record.log`; `record-build.log` |
| Phase 5.14.1 real CUDA 16-registration, sequential KV reuse and reset | PASS | `attention.log` |
| Phase 5.10 and 5.11 scripts | PASS | `phase510.log`, `phase511.log`; includes real-CUDA independent ledger consumers, stale generation and simulated mRoPE event failures; does not establish attention multistream safety |
| Real CUDA fixed attention fixture against reconstructed exact pre-change source | PASS, bit-identical hexadecimal floats for mRoPE prefill and one decode including Q/K/V, attention and output traces | `numerics-before.txt`, `numerics-after.txt`, `numerics-result.txt`; pre-change source hashes match `baseline-hashes.txt` |
| Host ASan | PASS in Phase 5.10/5.11 scripts | `phase510.log`, `phase511.log` |
| TSan with `-no-pie` | BLOCKED, exit 66 | `tsan.log`, `tsan-exit.txt` |
| Compute Sanitizer | BLOCKED, exit 255 before the first instrumented CUDA API | `sanitizer.log`, `sanitizer-exit.txt` |
| Pending-work session destruction, pending KV reset, registration failure, sync failure, cancellation/client disconnect, full multistream attention | NOT TESTED | No acceptance claim |
| Isolated gateway build | PASS | `build.sh`, `build.log`; SHA-256 `e79d957a1a4f061d33d4f970e6dbfa3a1741ba8220e3005ab2ad1b6805ddb7f0` |
| Qwen3.6 text and image HTTP requests | PASS, scoped one-token smoke checks | `text.log`, `image.log`; both HTTP 200 and nonempty tokens |
| SSE, checkpoint numerical baseline, TTFT and throughput | NOT TESTED | No performance or full regression claim |

New record test command: `nvcc -std=c++17 tests/inference_server/phase5142_record_boundary.cu -o /tmp/phase5142-record-test && /tmp/phase5142-record-test`. Attention fixture used `nvcc -std=c++17 --fmad=false tests/inference_server/phase5142_attention_numerics.cu <attention-source> -o <binary>` against the reconstructed pre-change and current sources, then `cmp` on outputs. Existing regression commands are `bash tests/inference_server/phase510_run.sh` and `bash tests/inference_server/phase511_run.sh`. TSan command used `g++ -std=c++17 -g -pthread -fsanitize=thread -no-pie tests/inference_server/phase510_lease_race_test.cpp -o /tmp/phase5142-tsan` followed by that binary. Simulated failures are not genuine CUDA or hardware faults.

## Remaining acceptance gates

Per-consumer execution authority and hazard ordering, multi-stream attention, all specified failure injections, pending GPU teardown/reset, request cancellation, full inference and SSE regressions, complete source provenance, and performance measurements remain blocked or untested. No production-readiness claim follows from these component checks.

The isolated build ran `bash reports/phase5_runtime_safety/phase5142_evidence/build.sh`. The image probe used `python3 tests/inference_server/phase59_multimodal_probe.py /tmp/neurx-phase5142-gateway/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg reports/phase5_runtime_safety/phase5142_evidence/image-server.log`; the text probe used the saved `phase5142_evidence/text-probe.py` with the same binary/model/image arguments and `text-server.log`. Both ran sequentially after a compute-process and free-memory check and shut down cleanly. One-token responses are not proof of full model correctness. The sanitizer retry used `timeout 30 compute-sanitizer --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 reports/phase5_runtime_safety/phase512.kATmqkqs/sanitizer-probe/probe`.
