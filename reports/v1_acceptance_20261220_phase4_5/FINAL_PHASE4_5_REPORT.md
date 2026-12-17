# Phase 4.5 — interim native scheduler evidence

**Overall PENDING.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`; prior reports and modified runner were preserved. Production gateway and scheduler were not modified. GPU remained occupied by an independent server, with about 2.8 GiB free; no model server was started or terminated.

## Native hooks and tests

`request_scheduler.h` is a diagnostic-only copy with hooks inside queue admission, acquisition, queue cancellation/timeout/shutdown removal, release and shutdown. Events carry monotonic timestamp, sequence, request, owner and queue ticket. `diagnostic_gateway.cpp` uses this scheduler copy; the source diffs are `scheduler.diff` and `gateway.diff`. The in-memory scheduler event vector is **not yet connected to the resource ledger or exported through the HTTP control path**. Worker execution/completion, all cancellation terminal paths, complete queue shutdown accounting and resource lifecycles remain incomplete. The copied scheduler's additional allocations and event recording change timing; functional equivalence is not proven.

`02_native_queue_admission.json` and `03_native_worker_acquisition_release.json`: **scoped PASS**. One hundred in-process cycles used native hooks to observe a real scheduler acquisition, a second request admitted then cancelled while queued, release and repeated shutdown. First-cycle raw events include timestamps, sequence and identities. The checker rejected no valid sequence. These tests do not cover cancellation racing with dequeue or active inference.

`06_negative_control_results.json`: **PENDING** overall. Four controls (release before acquisition, duplicate release, wrong-owner release, missing release) generated events through actual diagnostic scheduler methods and were detected; disabling the checker made each control miss the defect. Duplicate acquisition and the other seven requested registry/CUDA controls remain untested in this phase. This is not CUDA integration.

`05_gateway_scheduler_integration.json`: **PENDING**. The diagnostic gateway and native scheduler compiled together and the direct registry harness passed, but no HTTP handler request executed the combined hooks. Client disconnect, active cancellation, completion race and active/queued shutdown require further tests. The original gateway ledger retains incomplete cancellation terminal handling and incomplete cleanup/accounting.

`07_concurrency_tests.json`: **PENDING**. The above test uses actual concurrent queue wait/cancel but covers only a controlled pre-acquisition cancellation, not the full race matrix. `tsan_result.json`: **BLOCKED**: ThreadSanitizer returned 66 with unexpected memory mapping even with `-fno-pie -no-pie`. It did not execute tests.

`04_cancellation_path_audit.md` and `08_cuda_integration_preparation.md` document code paths and limitations. No real CUDA allocation, per-request device ownership, model shutdown, GPU inference or 100-request HTTP race was validated in this phase. Overall acceptance remains pending.

## Reproduction

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_5/native_scheduler_test.cpp -o /tmp/neurx-phase45-scheduler
/tmp/neurx-phase45-scheduler
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_5/scheduler_negative_test.cpp -o /tmp/neurx-phase45-negative
/tmp/neurx-phase45-negative
bash reports/v1_acceptance_20261220_phase4_5/build_host.sh
/tmp/neurx-phase45-host/neurx_serve
```

Next: connect the native event stream to a thread-safe ledger and per-request export, complete cancellation/terminal and worker lifecycle hooks, validate all remaining controls including checker-disabled tests, and run actual gateway/scheduler HTTP scenarios. Instrument actual CUDA allocation/free and session destruction before any device-safety claim.
