# Phase 4 — focused deterministic race evidence

Overall production acceptance: **PENDING**. HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`; no production gateway modification. The directory label is the requested evidence label; execution occurred 2026-12-17 Asia/Shanghai. Pre-existing work and reports remain untouched.

## Diagnostic audit

See `01_diagnostic_source_diff.md` for complete gateway and full-attention source diffs, including test metrics, barrier hooks and KV release instrumentation. The diagnostic build uses a copy and a parent-inherited unnamed socketpair; normal production build does not include the barriers. A socketpair has no path, socket permissions, or listener, so clients cannot connect as ordinary API users; same-UID processes with process-inspection rights or privileged processes are not excluded. The gateway's ordinary scheduling and cancellation logic are not intentionally changed, but the diagnostic streaming final event and DONE are sent as separate writes rather than the production combined write; this changes transport boundaries and prevents a claim of exact behavioral equivalence.

The hook sends only `H`; the controller knows the configured point and request ID but cannot independently identify them from the message. It must only run one selected request/point at a time. Worker acquisition is instrumented outside the scheduler, not between queue selection and transfer. No claimed deterministic queue-selection, shutdown, or CUDA-release barrier exists.

## Barrier protocol — scoped PASS

`02_barrier_protocol.json` records timestamped release, repeated activation, controller socket disconnect and 60-second timeout. The disconnect returned promptly and the actual timeout returned after approximately 60 seconds. Both produce an error on stderr and continue; they are not a proof for every abnormal process or scheduler state. An initial unmatched-point check incorrectly treated readable EOF as a hit and was recorded FAIL; a corrected read observed empty EOF and passed. Reproduce with `python3 reports/v1_acceptance_20261220_phase4/protocol_test.py`; build the helper with `g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4/barrier_protocol_child.cpp -o /tmp/neurx-phase4-barrier-protocol`.

## Terminal transition versus cancellation — scoped PASS; acceptance gate PENDING

`03_terminal_cancel_race.json` records 100 completed real-model HTTP repetitions with individual barrier timestamps, registry/active metrics before cancellation, response, and metrics after cleanup. The script accepts a cancellation at the terminal barrier, releases the worker, and requires a single HTTP 409 `request_cancelled`, zero observed registry/active counts, zero logical cache length, and zero tracked KV free failures. All 100 observed the expected response, registry cleanup, logical reset and one cancellation-counter increment. The instrumentation does not directly count every terminal transition, worker release, or request-owned CUDA allocation. The server exited 0 and the tracked KV buffers reached zero on shutdown. This is a scoped result, not proof of every acceptance criterion. Run `python3 -u reports/v1_acceptance_20261220_phase4/terminal_100.py` after rebuilding the diagnostic binary; output files use exclusive creation for the server log.

The run used one loaded model, completed in 699.1 seconds and recorded one request at the barrier and zero registered/active requests after each iteration. `05_resource_cleanup.json` summarizes the counters.

## SSE — PENDING

`04_sse_finalization_race.json` preserves exploratory results from the interrupted prior run. Cancellation around before-token, before-DONE and after-DONE was observed once each, but all cancellation/disconnect boundaries are not covered, and splitting writes changes production send boundaries. Further expansion remains gated on completing the focused HTTP race acceptance.

## Resource cleanup and remaining blockers

The instrumented K/V buffers are session-owned, retained for reuse and freed at clean shutdown; live capacity is distinct from logical cache length and from request-owned resources. The existing counters measure 20 K/V allocations and failed frees, but do not enumerate request-owned allocations or record exactly-once release per request. They cannot prove no untracked device allocation, no double cleanup, or no use-after-free. Complete worker/registry release counters and CUDA ownership instrumentation are still needed.

Full-model ASan remains blocked by CUDA initialization; two-session isolation remains blocked on available GPU memory; full Phase 4 regression and controlled shutdown/queue/GPU lifecycle tests remain pending. Prior scoped sanitizer and integration passes are documented in the Phase 2 and Phase 3 reports, not represented as new Phase 4 regression passes.

## Phase 4.2 recovery addendum

The 100/100 Phase 4 evidence above remains unchanged. An independent Phase 4.2 audit found that the existing tracker misses duplicate CUDA release and missing unregistration, and that its negative-control script hard-codes detection outcomes. An independent host-only accounting prototype detects those faults but is not connected to the actual gateway or CUDA. An already-running server occupied most GPU memory, so no new controlled real-model run was started. See `../v1_acceptance_20261220_phase4_2/13_recovery_and_audit.md`. Overall acceptance remains **PENDING**.
