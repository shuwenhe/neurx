# Next mission implementation

**Status: PARTIAL.** One bounded hardening change was made; the requested production lifecycle contract is not complete.

The default compilation of `CudaAllocationLedger` now forces registered allocations into lease mode and excludes the eight legacy caller-reported completion methods. `CudaResourceUse::submit`, which exposes a raw pointer directly, is likewise excluded by default. The historical component tests explicitly define `NEURX_TEST_LEGACY_LEDGER_APIS` so their legacy behavior remains testable. A compile-time error rejects combining this flag with `NEURX_PRODUCTION_LEDGER_ENFORCEMENT`. The new `tests/inference_server/next_mission_legacy_guard.sh` checks the default interface, flag conflict, and raw submit. The initial negative check failed before the change, then passed afterward.

This does not prevent an alternate build from deliberately defining the test-only flag without the production flag, and does not prevent bypassing the ledger or retaining a raw pointer passed to `CudaScopedAccess::launch`. It does not cover unregistered allocations, session identity, asynchronous shutdown, exception safety, or request cancellation. The production binary has not been rebuilt or replaced. No claim is made that this change makes the runtime safe for deployment.

Existing uncommitted source and evidence were preserved; see the captured baseline diff and status. Historical test source files were modified only to opt into their legacy interface explicitly.
