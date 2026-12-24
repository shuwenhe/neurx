# Phase 5.14.4.12 — Baseline Follow-up

**Status: BLOCKED.** This is a separate follow-up; the existing phase report is preserved. No production source, installed gateway, or prior report was changed in this investigation.

## Baseline

HEAD: `844c1583255c3ebad26675102a2596adddec3900`. Preflight `git status --short --untracked-files=all` showed only `?? reports/phase5_runtime_safety/PHASE514412_FINAL_REPORT.md` and `?? tests/inference_server/phase514412_authorization.cu`. Both were read; tracked and staged diffs were empty.

Reproduction, on the local CUDA device:

```sh
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -DNEURX_TEST_FAILURE_INJECTION -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT tests/inference_server/phase514412_authorization.cu backend/platform/cuda/hybrid_moe_bf16.cu -o /tmp/neurx-phase514412-baseline && /tmp/neurx-phase514412-baseline
```

Exit 23: `FAIL authorization rejection poisoned session: quarantined MoE session`. nvcc also reported existing unused-function warnings for `cast_bf16` and `clear_bf16`. Baseline binary SHA-256: `2059ab5d671c58091bf0cc983f6c91a69b62971690a5a34b816b489de87b3b7f`. Installed gateway SHA-256: `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`; it was neither rebuilt nor replaced.

## Root cause and safety boundaries

`MoESession::forward` constructs a transaction before its second cancellation check and authorization. The constructor reserves ledger leases and can enqueue stream dependency waits. If authorization throws, the transaction destructor quarantines its reservations; the forward catch also unconditionally marks the session quarantined. The test demonstrates the resulting failure on the same session.

`RequestLifecycle::try_authorize_submission()` linearizes with cancellation under its mutex. Its contract requires resources already held and requires a successful authorization to be completed or quarantined, even if cancellation subsequently wins. Moving authorization before preparation without a new contract would change that guarantee.

An unsubmitted transaction cannot be blindly rolled back: preparation can have enqueued `cudaStreamWaitEvent` and created CUDA event handles, and other transactions may affect the same ledger entries. A safe rollback must atomically validate its exact unclaimed leases and concurrent ledger states, retain dependency event lifetimes, and define failure handling for partially constructed transactions. A claimed transaction or uncertain submission must remain quarantined. The existing ledger records neither a complete completion obligation for unpublished GPU work nor an independently verified drain token. Absence of a published event therefore cannot authorize release.

`MoESession` uses a `unique_ptr<Impl>`, and its default destructor is not synchronized with the lifetime of a concurrent member invocation. An internal mutex cannot by itself make concurrent destruction of the C++ object and a method call well-defined; the API/caller ownership protocol must first ensure the object stays alive. Gateway shutdown stops its scheduler and joins workers, but this inspection alone does not prove all GPU completion paths.

## Outstanding

Authorization rollback, authoritative submission state, event RAII, physical drain, concurrency tests, full regressions, sanitizers and real-model validation remain unimplemented or unrun in this follow-up. No production acceptance is claimed. Next engineering step: define and test the transaction's pre-commit rollback and event/dependency lifetime protocol under the ledger lock, along with a session lifetime contract; then implement submission completion obligations and drain without inferring completion from a missing event. All post-submission uncertainty must retain allocations.
