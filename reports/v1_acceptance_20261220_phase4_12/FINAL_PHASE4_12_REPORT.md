# Phase 4.12 — interim native admission evidence

**Overall PENDING.** HEAD `a4a39c3ea680b089166675b65fcde070a917fea6`, equal to the previously verified commit and therefore its descendant. Prior reports and untracked files were preserved. Production gateway and scheduler sources were not modified. Another model server occupied most GPU memory, leaving about 2.8 GiB free; it was not terminated, and no competing model server was started.

`02_native_admission_integration.json`: **scoped PASS**. Four actual diagnostic scheduler host events were received over a pre-created local socket, committed to a SQLite spool and acknowledged only after each commit; the native process observed final admission ACK 4. Reopening the spool showed four pending records. This is a host scheduler harness, not actual gateway/HTTP inference. Socket sends happen before persistence, can be rejected or lost, and do not establish durable admission. The cumulative ACK reader does not validate each ACK identity, and the process does not durably report all generated events or rejection details.

`05_automatic_replay.json`: **scoped PASS** for four native scheduler records after a simulated interruption between controller commit and producer checkpoint: reopening both SQLite stores and manually invoking replay yielded one duplicate and three new controller records, followed by validated framed ACKs and no pending records. This is a simulated boundary inside a host test, not a killed producer, actual bridge reconnect, process crash, or production gateway test. It does not establish general end-to-end at-least-once delivery or durable recovery.

`09_negative_controls.json`: **PENDING** overall. One control used a SQLite trigger to fail actual native-record insertion; no admission ACK was sent and the producer timed out with ACK 0. It is not a real disk-full test, and the other requested faults remain unexecuted. `01_durable_admission_design.md` and `native_source.diff` describe the limited changes.

Full durable native admission, process-wide unique identities, bounded database/WAL/memory storage, all event state transitions, automatic reconnect/restart, validated ACK checkpoints, final native loss counters and EOS reconciliation remain **PENDING**. The spool limits row count and payload bytes, not actual database or WAL size; no bounded-storage claim is made. Unified lifecycle checker, HTTP scenarios and real CUDA/session accounting also remain **PENDING**. Real-model tests are **BLOCKED** by the existing GPU workload and **PENDING** integration. TSan remains **BLOCKED** from the earlier independently reproduced startup failure. `12_cuda_session_design.md` and `13_s_language_abi_boundary.md` are future preparation, not executable CUDA or S integration.

## Reproduction

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_12/native_admission.cpp -o /tmp/neurx-phase412-native
python3 reports/v1_acceptance_20261220_phase4_12/native_admission_test.py
python3 reports/v1_acceptance_20261220_phase4_12/replay_integration.py
python3 reports/v1_acceptance_20261220_phase4_12/admission_failure_test.py
```

Scripts overwrite their own result JSON; copy the report directory first to preserve this evidence. Next: move native admission into a bounded queue and durable spool outside scheduler/registry locks, validate each ACK and run identity, record persistent rejection and recovery state, enforce actual database/WAL limits, and test real disconnects and process restarts before completing the unified lifecycle checker or HTTP acceptance.
