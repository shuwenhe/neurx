# Phase 4.13 — S native durable pipeline

Overall production acceptance: **PENDING**. Phase 4.13 end-to-end implementation and acceptance: **BLOCKED**.

NeurX HEAD: `a4a39c3ea680b089166675b65fcde070a917fea6`. S source HEAD: `88c2b6c6f298d392c5e5c1566983d2941378b228`. The installed compiler reports `S compiler dev-88c2b6c6f` with a modified working tree. The isolated rebuild reports `dev-unknown`; its preserved source diffs are in `s_compiler_prototype/`. Existing S compiler changes and historical NeurX reports were preserved. No production gateway changes, commits, or pushes were made. Environment and workload evidence is in `00_environment.json` and accompanying logs.

| Scope | Status | Evidence and limitation |
| --- | --- | --- |
| S native build and executable state transition matrix | PASS | `02_s_event_model.json`, `s_event_model/`; this is a partial model, not the complete required event model or pipeline. |
| S struct/value, basic file I/O, Unix socket creation | PASS | Minimal executable probes described in `01_s_capability_audit.md`; no C-layout, durability or socket transport assertion. |
| SQLite integer-only external calls | PASS | Isolated compiler prototype builds and runs `sqlite_init_probe/main.s` against SQLite; details in `04_s_sqlite_spool.json`. |
| SQLite pointer ABI and spool | BLOCKED | `sqlite_pointer_probe/main.s` fails compilation; no database was opened and no transactions or durability measurements were performed. The compiler backend excludes external pointer parameters from its supported subset. The prototype is not merged into the original compiler checkout. |
| Durable admission, transport, ACK/replay, recovery, loss accounting, lifecycle ledger | BLOCKED | Depend on missing implemented and validated S components; no real event records or counter reconciliation produced. |
| Full negative controls and Gateway integration | BLOCKED | No integrated pipeline or controller exists to exercise these controls. |
| S CUDA interoperability | PENDING | No S CUDA ABI test was executed; see `12_s_cuda_abi.md`. |
| Controlled real-model HTTP acceptance | BLOCKED | Pipeline prerequisites are incomplete and an unrelated GPU workload was present; no competing model server was started. |

The S model contains a transition function and caller-supplied identity comparison. It does not implement all requested fields, event ID generation, monotonic sequencing, durable storage, or concurrency guarantees. Its tests do not establish lifecycle correctness in NeurX.

The compiler prototype extends the existing Linux/amd64 signed-int C ABI subset to link SQLite; it does not provide a pointer-safe FFI. An isolated compiler was built with `make compiler`, then the three SQLite integer calls and existing libc probe were built and executed. The existing compiler build orchestration invokes pre-existing build tooling; no new Python, C, or C++ pipeline implementation was added. See the capability audit and logs for exact commands and outputs. The isolated compiler change has not received the complete compiler regression suite and should not be treated as production-ready.

No SQLite database or WAL was created by these probes; database size, WAL size, raw pipeline records and counter reconciliation are therefore unavailable. Subsequent work must first implement and validate safe external pointer and ownership ABI in S, then implement the SQLite spool and independently test admission, transport, recovery and lifecycle accounting before attempting the HTTP race. Acceptance remains pending.
