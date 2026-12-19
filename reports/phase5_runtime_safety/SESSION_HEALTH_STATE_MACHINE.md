# Session health

Implemented: PASS (controlled-restart policy). Unit tested: PASS (scoped). Production integration tested: PASS (scoped). Real-model tested: PASS (scoped). GPU validated: PENDING. Production accepted: PENDING.

`src/serving/native/session_health.h` owns the mutex-protected state: INITIALIZING, READY, IN_USE, RESETTING, QUARANTINED, RECOVERING, SHUTTING_DOWN, FAILED. State changes are logged. Only READY can acquire the execution lease. The scheduler serializes request execution, and the worker acquires health after scheduler admission before touching the session. A reset succeeds back to IN_USE while the worker still holds its lease; release of the reference then makes it READY. A reset failure quarantines it. The RECOVERING transitions are defined but no production in-process recovery operation is enabled; restart constructs a new session.

`phase53_cpu_regression.log` records state and scheduler tests. Production and injected real-model state events are in `phase53_production_server.log` and `phase53_injection_queue_server.log`. These do not prove all shutdown, accounting-failure or concurrency paths.
