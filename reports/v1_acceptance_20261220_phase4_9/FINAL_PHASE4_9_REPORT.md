# Phase 4.9 — interim native event delivery

**Overall PENDING; production readiness is not established.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Prior reports and modified user files were preserved. Production gateway and scheduler were not changed. Another model server continued to occupy most GPU memory; no competing server was started or terminated.

`02_gateway_native_event_delivery.json` and `03_ack_delivery.json`: **scoped PASS** for 415 actual diagnostic Runtime registry method events received through the existing native Unix socket, forwarded by a host bridge using the unchanged Phase 4.8 framed protocol, persisted with per-record fsync and acknowledged; the bridge's EOS handshake completed. Full raw native event bytes are in `gateway_controller_evidence.jsonl`. This uses direct host registry calls, not HTTP or real inference. No scheduler events were exercised in this run. The native sender still uses a nonblocking socket with no exported final generation/drop counters and can lose events under backpressure; therefore these results do not establish general source-to-controller reliable delivery or production-safe behavior. This run's controller records 415 received and persisted; it cannot independently prove the source did not generate other unobserved trailing events.

`05_deduplication.json`: **scoped PASS** for an independent SQLite fixture covering reopen/replay of identical data, conflicting identity, sequence gap, and record-count cap. The fixture is not wired to the gateway bridge, does not implement a persistent producer spool or byte cap, and cannot establish reconnect/replay, at-least-once delivery or effectively-once ingestion for NeurX. See `01_transport_integration_design.md` for both components and their limits.

Reconnect/replay with an integrated transport, producer restart, full loss and bounded storage accounting, native-source EOS, the original 167-event regression, remaining negative controls, complete unified lifecycle checking, and HTTP scenarios remain **PENDING**. GPU real-model testing is **BLOCKED** by the existing workload and **PENDING** completion of diagnostic integration. No CUDA events were fabricated; `13_cuda_session_integration_design.md` describes ownership preparation. `14_tsan_results.json`: **BLOCKED**, the existing minimal independent TSan control did not execute successfully; see the previous TSan evidence for reproducible startup mapping failure.

## Reproduction

```
python3 reports/v1_acceptance_20261220_phase4_9/bridge_test.py
python3 reports/v1_acceptance_20261220_phase4_9/durable_store_test.py
```

`bridge_test.py` opens its evidence JSONL exclusively; use a fresh copied evidence directory to preserve this run and avoid overwriting. It requires the previously built `/tmp/neurx-phase47-host/neurx_serve`; build it with `bash reports/v1_acceptance_20261220_phase4_7/build_host.sh`. The local test bridge is not an inference server.

Next: move native producers onto a bounded, independently accountable queue/spool outside scheduler and registry locks; persist stable event identity before transmission; integrate durable deduplication, replay/reconnect, explicit loss accounting and native EOS; exercise failure/restart controls; then connect the invariant checker and run actual HTTP scenarios. Do not infer no resource leaks from missing device events.
