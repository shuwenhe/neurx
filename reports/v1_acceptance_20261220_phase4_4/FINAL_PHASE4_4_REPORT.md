# Phase 4.4 integration — interim report

**Overall PENDING.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Existing work and reports were preserved; production gateway source was not changed. The diagnostic gateway copy and `gateway.diff` show all current modifications. The diagnostic copy does not cover all requested lifecycle boundaries and is not an acceptance-ready build.

`02_gateway_lifecycle.json`: **scoped PASS** for 100 normal direct calls through real `Runtime` registry methods in the diagnostic copy; duplicate terminal, duplicate unregistration, and missing unregistration were detected through its current ledger hooks. This is host-only, not HTTP or inference. The checker-disabled controls and five other requested faults at real boundaries remain **PENDING**.

`03_scheduler_worker_lifecycle.json`: **scoped PASS** for 100 real scheduler acquisitions/releases, queued cancellations, and repeated shutdown. The test wrapper manually calls the ledger around those operations; it does not exercise the diagnostic gateway handler's worker hooks or instrument scheduler internals. Real queue admission/removal and ownership transfer hooks remain **PENDING**.

`tsan_result.json`: **BLOCKED**; ThreadSanitizer exited 66 before tests with `unexpected memory mapping`. Synthetic ledger concurrency tests in the prior report are not a substitute for a ThreadSanitizer pass.

CUDA allocation/free instrumentation, request and session ownership, KV capacity, session destruction, diagnostic shutdown accounting, and per-event sequencing/export remain **PENDING**. No CUDA resource or HTTP-race result artifact is claimed. The existing model server occupied most of the GPU with approximately 2.8 GiB free; a second model server was not started. The requested real-model controlled race is **BLOCKED** by current GPU occupancy and also **PENDING** completion and validation of instrumentation. The independent workload was not terminated.

## Reproduction

```
bash reports/v1_acceptance_20261220_phase4_4/build_host.sh
/tmp/neurx-phase44-host/neurx_serve
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_4/host_scheduler_test.cpp -o /tmp/neurx-phase44-scheduler-test
/tmp/neurx-phase44-scheduler-test
g++ -std=c++17 -pthread -O1 -g -fsanitize=thread reports/v1_acceptance_20261220_phase4_3/ledger_test.cpp -o /tmp/neurx-phase44-ledger-tsan
/tmp/neurx-phase44-ledger-tsan
```

Next: complete actual cancellation and scheduler hooks with sequenced, timestamped events; integrate generation-based CUDA resource identities at successful and failed operation boundaries and session teardown; validate all eight controls and disabled-checker controls against that integration; then run controlled real-model HTTP races after the GPU is naturally free. Do not infer zero allocations from absent hooks.
