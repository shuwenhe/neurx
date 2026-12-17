# Phase 4.8 — interim transport investigation

**Overall PENDING; production acceptance is not established.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Existing modified and untracked work was preserved; production gateway and scheduler sources were not changed. The GPU remained occupied by another workload, leaving insufficient space for a second full model; that workload was not terminated.

## Isolated framed transport

`protocol.py` is a host-only Python prototype, not integrated with the diagnostic gateway or native event producers. `transport_tests.json` records **scoped PASS** for 415 generated, fsynced and acknowledged test records, zero pending ACKs and a validated EOS acknowledgment; checksum, truncation, oversize and sequence-gap controls also passed. `06_transport_fault_injection.json` records **PENDING** overall: six executed controls detected corruption, truncated frame, oversized frame, incorrect EOS count, out-of-order ACK and disconnect before the first event. These are isolated prototype results, not actual gateway events.

The prototype uses a network-order length prefix, version, frame type, sequence/event ID, request/owner IDs, payload length and CRC32; it reads a stream independently of socket read boundaries. It is stop-and-wait with at most one in-flight event and five-second socket timeouts. The controller fsyncs each evidence record before acknowledging it. `01_transport_protocol.md` describes important limits: no retries, replay, reconnect, deduplication, comprehensive delivery/loss accounting, or production-safe failure isolation; test-side input, collected records, and evidence storage are not fully bounded. Consequently the requested reliable bounded transport remains **PENDING**, and no claim of exactly-once network delivery or complete loss accounting is made.

## Prior reset

`08_original_167_event_failure_analysis.md` and `reset_control.log` show that unread acknowledgment data can cause an equivalent Unix socket reset in a minimal independent control. This is a plausible mechanism, not proof of the exact original cause. The original sender lacked exported loss counters and an EOS handshake; actual missing events cannot be reconstructed from its evidence. The earlier 415-event no-ACK run remains limited.

## Outstanding acceptance

The diagnostic gateway is not connected to this prototype. Full transport fault matrix, queue bounds, reconnect and shutdown behavior, gateway regression, unified invariant checker, 15 integrated lifecycle controls, and HTTP lifecycle scenarios remain **PENDING**. Real-model tests are **BLOCKED** by GPU occupancy and **PENDING** the missing integration. No synthetic CUDA events were generated; `12_cuda_session_integration_design.md` preserves the source-level preparation. `13_tsan_results.json`: **BLOCKED**, minimal TSan again exited 66 before running with unexpected memory mapping; compiler and environment details are in the previous report.

## Reproduction

```
python3 reports/v1_acceptance_20261220_phase4_8/protocol_test.py
python3 reports/v1_acceptance_20261220_phase4_8/fault_test.py
python3 reports/v1_acceptance_20261220_phase4_8/reset_control.py
```

These scripts write or replace their own Phase 4.8 test-result JSON; copy the directory to a new location first to preserve the recorded run. Next priority: implement bounded producer/controller state, explicit counters and failure status, reconnect/deduplication and EOS fault handling; integrate with real diagnostic event producers only after host fault tests pass, then run the gateway regression before lifecycle acceptance.
