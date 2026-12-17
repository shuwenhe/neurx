# Phase 4.6 — interim shared-event evidence

**Overall PENDING.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Production gateway and scheduler were not modified. Prior evidence and modified runner were preserved. The independent model server remained active; the GPU had approximately 2.8 GiB free, so no competing model server was started.

`01_unified_event_schema.md`, `gateway.diff`, and `scheduler.diff` describe the diagnostic-only prototype. The scheduler now emits its native events directly into a common process-local stream also used for several gateway registry observations. Events have a mutex-serialized sequence, monotonic timestamp, request/owner ID, component, kind and result. This is **not** a completed unified resource ledger: no HTTP-controller export, complete invariant checker, CUDA/session events, delivery-failure reporting or full cancellation/cleanup semantics exist. Event names are not yet the complete requested schema. The current gateway cleanup observation must not be treated as proof that resources have been released.

`02_gateway_ledger_integration.json`: **scoped PASS** for 100 direct diagnostic Runtime registry method calls and prior registry accounting fault checks. The harness verifies that gateway observations reach the shared stream, but does not issue HTTP requests or verify all event fields for each registry request. `03_scheduler_ledger_integration.json`: **scoped PASS** for one native scheduler acquisition and queued cancellation emitted into the shared stream with two distinct owners. This is not a complete resource-ledger or HTTP integration. `04_event_ordering.json`: **scoped PASS** for 40 concurrent scheduler requests, 121 consecutively ordered event IDs and expected owner attribution. This does not test cross-component ordering under actual HTTP.

The 15 requested integrated negative controls, checker-disabled tests, all HTTP scenarios, graceful session accounting, and real model race remain **PENDING**; the old scheduler or host-only fixture results do not satisfy them. GPU real-model validation is **BLOCKED** by the currently occupied GPU and **PENDING** completion of instrumentation.

`13_tsan_investigation.json`: **BLOCKED**. A minimal independent program compiled with GCC ThreadSanitizer exited before main with `FATAL: ThreadSanitizer: unexpected memory mapping`. Kernel, compiler, ASLR setting, runtime path, and exact commands are recorded. This local reproduction does not establish the root cause and ordinary concurrency tests do not replace TSan. `14_cuda_integration_design.md` records the existing source-level CUDA ownership preparation; no synthetic CUDA allocation events were generated.

## Reproduction

```
bash reports/v1_acceptance_20261220_phase4_6/build_host.sh
/tmp/neurx-phase46-host/neurx_serve
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_6/unified_scheduler_test.cpp -o /tmp/neurx-phase46-unified-scheduler
/tmp/neurx-phase46-unified-scheduler
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_6/unified_concurrency_test.cpp -o /tmp/neurx-phase46-concurrency
/tmp/neurx-phase46-concurrency
g++ -std=c++17 -pthread -g -O1 -fsanitize=thread reports/v1_acceptance_20261220_phase4_6/tsan_minimal.cpp -o /tmp/neurx-phase46-tsan-minimal
/tmp/neurx-phase46-tsan-minimal
```

Next: implement a single invariant checker and private per-request event export; record actual cancellation, worker completion, ownership transfer and cleanup at operation boundaries; integrate CUDA/session ownership and delivery-failure reporting; validate all 15 negative controls including disabled-checker controls; then run the real HTTP matrix and, when GPU capacity is naturally available, the 100 real-model controlled races. Do not infer no outstanding resources from missing events.
