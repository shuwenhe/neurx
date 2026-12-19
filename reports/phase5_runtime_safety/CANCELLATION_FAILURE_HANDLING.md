# Cancellation failure handling

Implemented: PASS (scoped). Unit tested: PASS (scoped). Production integration tested: PASS (test-only injection). Real-model tested: PASS (test-only injection). GPU validated: PENDING. Production accepted: PENDING.

The asynchronous endpoint returns 202 for acceptance, not completion. A successful cleanup releases the logical borrowed reference and session lease before CANCELLED. Reset failure quarantines the session, releases the logical borrow without destroying model weights, marks FAILED, and returns `cancellation_cleanup_failed` (500 for non-streaming, SSE error after a stream has begun). Quarantined requests receive 503 `session_quarantined`. Unexpected worker exits fail closed. Release accounting failure quarantines the session and logs the outstanding ledger entry before request unregistration; it is not retried. The per-request ledger itself is then destroyed.

`phase53_injection_queue_probe.log` and `phase53_injection_queue_server.log` show a test-only exception at the reset boundary, after a real streamed token: 202, QUARANTINED, reference release, FAILED, and a cleanup error. This simulates a failure; it is not a hardware CUDA synchronization failure. Reference ledger events alone do not establish physical CUDA allocation reclamation.
