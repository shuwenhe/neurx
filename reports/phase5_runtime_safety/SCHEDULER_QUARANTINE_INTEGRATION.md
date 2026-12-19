# Scheduler and quarantine

Implemented: PASS (scoped). Unit tested: PASS (scoped). Production integration tested: PASS (test-only injection). Real-model tested: PASS (test-only injection). GPU validated: PENDING. Production accepted: PENDING.

The existing scheduler allows one active worker. Health acquisition is atomic and occurs after scheduler admission; the scheduler lease remains held through cleanup and health transition. In `phase53_injection_queue_server.log`, B queued while A ran, A entered RESETTING then QUARANTINED, and B was subsequently dispatched but did not acquire a model-session reference; its response was 503. A later request was likewise rejected. The CPU combined scheduler/lifecycle/ledger test is in `phase53_cpu_regression.log`. Stress-level race coverage remains PENDING.

On final test binary `de33b63b...`, the queued-request checks also passed for injected reset failure (`phase53_verified_nonstream_server.log`) and reference-release failure (`phase53_verified_release_server.log`). Neither queued request acquired a session reference.
