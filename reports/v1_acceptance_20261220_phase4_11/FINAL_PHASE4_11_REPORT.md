# Phase 4.11 — interim native counter and checkpoint evidence

**Overall PENDING.** HEAD `a4a39c3ea680b089166675b65fcde070a917fea6`; it equals and therefore descends from the previously verified commit. The earlier untracked Phase 4.10 evidence and all existing work were preserved. Production gateway and scheduler sources were not modified. Another model server remained active with approximately 2.8 GiB free, so no competing model server was started or terminated.

`02_native_generation_counters.json`: **scoped PASS** for a four-event native diagnostic scheduler host test. With an open local socket, generated/sent/rejected were 4/4/0; with a disconnected peer they were 4/0/4, with first/last rejected sequence IDs 1 and 4. This is direct socket-send accounting, not proof of persistence, receipt, ACK, complete rejection identities or gateway integration. `01_native_event_capture_design.md` and `native_source.diff` describe the diagnostic-only changes and gaps.

`05_ack_checkpoint.json`: **scoped PASS** for an isolated SQLite fixture. After checkpointing record 1 and reopening the database, record 2 remained pending; the fixture detected conflicting identity, gap, unknown ACK and oversize payload. `09_negative_controls.json` is **PENDING** overall: isolated tests detected payload-byte quota exhaustion and an injected SQLite transaction error. They did not inject real disk full, power loss, corruption, network disconnect, or failures into the native sender and actual controller. SQLite WAL and database sizes before and after a `wal_checkpoint(TRUNCATE)` are recorded in `05_ack_checkpoint.json`.

This spool is not connected to the native bridge or controller, and limits payload bytes rather than bounding SQLite database, WAL, shared-memory and filesystem growth. It cannot establish a bounded persistent producer spool, end-to-end automatic replay, restart recovery, full negative-control matrix or final counter reconciliation. The previous 415-event Phase 4.10 result remains scoped and does not prove source losslessness. Unified lifecycle checking, HTTP acceptance, CUDA/session accounting and S interoperability are **PENDING**; the existing GPU workload makes real-model testing **BLOCKED**. TSan remains **BLOCKED**, with earlier startup failure recorded in `../v1_acceptance_20261220_phase4_10/13_tsan_results.json`. `12_cuda_session_design.md` and `13_s_language_compatibility.md` are preparation only; no CUDA or S lifecycle events were invented.

## Reproduction

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_11/native_counter_test.cpp -o /tmp/neurx-phase411-native
python3 reports/v1_acceptance_20261220_phase4_11/native_counter_controller.py
python3 reports/v1_acceptance_20261220_phase4_11/spool_test.py
python3 reports/v1_acceptance_20261220_phase4_11/spool_fault_test.py
```

These scripts replace their own result JSON files; copy the report directory first to preserve this run. Next: connect real gateway/scheduler event generation to bounded admission and durable spool outside critical locks, expose permanent failure and full native counters, add acknowledgment checkpoints and recovery to the actual bridge, test crash and capacity boundaries, then proceed to lifecycle and HTTP acceptance. Do not infer successful delivery from a local socket send.
