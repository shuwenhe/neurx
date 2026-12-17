# Phase 4.10 — interim SQLite bridge evidence

**Overall PENDING; production acceptance is not established.** Current HEAD `a4a39c3ea680b089166675b65fcde070a917fea6` (a descendant of the earlier `e80a74b8e613ffd27442d798f051958409e3ec16`); the working tree was clean at inspection. Existing evidence was preserved and no production gateway or scheduler source was modified. The independent model server remained active and GPU memory free was about 2.7 GiB, so no competing model server was started.

`03_durable_spool_integration.json`: **scoped PASS**. A host registry harness emitted 415 native diagnostic events; the bridge received and sequence-checked 415, committed 415 to a SQLite spool, sent 415 via the prior framed protocol, and a separate SQLite controller committed and acknowledged 415. Its bridge-to-controller EOS was acknowledged. The databases are in `native_spool_evidence/`; `00_environment.json` records the earlier-built harness binary's SHA-256. This is not HTTP or model inference. The native sender's final generated, rejected and dropped counts are unavailable, and its socket can drop events before the spool, so 415 received/acked does **not** prove no native events were lost. The existing binary has not been verified against current HEAD.

`04_ack_and_replay.json`: **scoped PASS** for manually replaying one previously acknowledged native event from the stored spool to a reopened controller, which recognized the identical record as a duplicate and ACKed it. This is not an automatic reconnect, unacknowledged replay, producer restart or crash-recovery test.

`01_event_loss_analysis.md` documents remaining failure points. A row cap exists but no end-to-end byte cap, ack checkpoint, comprehensive counters, automatic replay, stable cross-process event identity, native EOS or producer-side durable spool has been established. Native loss prevention, complete accounting, all requested reconnect/fault controls, unified lifecycle checker and HTTP scenarios remain **PENDING**. GPU real-model work remains **BLOCKED** by the independent workload and **PENDING** missing integration. TSan is **BLOCKED**, see `13_tsan_results.json`; CUDA ownership design is in `12_cuda_session_design.md` and no CUDA events were fabricated.

## Reproduction

```
python3 reports/v1_acceptance_20261220_phase4_10/spool_test.py
python3 reports/v1_acceptance_20261220_phase4_10/replay_test.py
```

The test uses `/tmp/neurx-phase47-host/neurx_serve` and requires a fresh report directory because `native_spool_evidence` is created exclusively. Run only on copied files if preserving this evidence. The harness is host-only and does not start a model server.

Next: implement bounded native producer admission with explicit failure accounting and a final sender summary; add stable event/run IDs, persistent ACK checkpointing and replay to the actual bridge, enforce storage byte quotas, and test disconnect/restart/corruption before connecting a lifecycle checker or claiming no loss.
