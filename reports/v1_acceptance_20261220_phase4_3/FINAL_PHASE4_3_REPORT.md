# Phase 4.3 — interim ledger evidence

**Overall PENDING; production readiness is not established.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Existing reports and modified runner were preserved; production source was not modified. Approved execution was used because normal sandbox startup remains unavailable. `00_environment.json` records the environment.

## Host ledger tests

The isolated diagnostic prototype and test are `ledger.h` and `ledger_test.cpp`. Reproduce with:

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_3/ledger_test.cpp -o /tmp/neurx-phase43-ledger-test
/tmp/neurx-phase43-ledger-test
```

`05_negative_control_results.json`: scoped PASS for detecting duplicate terminal, duplicate unregistration, missing unregistration, duplicate worker release, duplicate/missing CUDA release, wrong-owner release, and unknown release in the prototype checker. These are injected host events, not faults injected at actual production operation boundaries.

`06_tracker_concurrency_tests.json`: PENDING. Eight threads each recorded and released 100 synthetic resources with a reused synthetic pointer, and repeated cleanup, two-tenant request-ID reuse, and failed allocation/release were checked. Session destruction, diagnostic shutdown, actual pointer reuse by CUDA, and concurrent gateway paths were not tested. The prototype currently does not support independent session ownership or record every failed/repeated release attempt as a separate event.

## Integration and real-model verification — PENDING

No hooks were added to Gateway, Scheduler, or CUDA operations. No actual allocation/release event, session KV ownership, per-request cleanup, negative control at real operation boundaries, or 100-request Phase 4.3 HTTP race is claimed. The existing independent model server occupied approximately 11.7 GiB on the 16 GiB GPU during inspection, leaving insufficient free memory for a second full model; it was not terminated. Real-model testing is BLOCKED by current GPU availability and also PENDING required integration and negative-control coverage. Prior Phase 4 100-request results remain unchanged and do not substitute for this phase.

Next: implement a diagnostic-only build with ledger hooks at actual gateway registry, scheduler acquisition/release, CUDA allocation/free and session K/V ownership boundaries; add actual owner and resource identities, successful/failed operation events, and a private auditable per-request export. Validate concurrency/session destruction and the eight fault injections against that integrated ledger, then run the controlled 100-request real-model race once sufficient GPU capacity is free. Never infer zero request-owned resources from absent instrumentation.
