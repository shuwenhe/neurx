# Phase 5.12 bounded lifecycle fix

**Scoped implementation and regression: PASS; production-wide lifecycle: BLOCKED.** `FullAttentionSession` previously constructed `Impl` and allocated/uploaded weights before its own constructor completed. When a CUDA operation threw, the outer session destructor could not run; the `unique_ptr` destroyed `Impl`, whose destructor frees the allocations. CUDA failure can leave completion uncertain, making this cleanup unsafe.

`backend/platform/cuda/retain_on_cuda_failure.h` and `hybrid_attention_cuda.cu` now retain the partial `Impl` when a `CudaFailure` escapes its allocation/upload sequence. The host and GPU allocations intentionally remain until process teardown. Non-CUDA exceptions preserve the existing RAII behavior. This is retention, not authoritative ledger quarantine, recovery, or proof for all exceptional paths. In particular vector bookkeeping failures, other allocation owners, asynchronous raw-pointer escape, and MoE/vision remain outside its coverage.

A simulated failure is injected after a successful real CUDA weight upload by a test-only hook. The pre-fix executable rejected the retention assertion (`constructor-red.log`, exit 1); the fixed executable retained a device allocation (`constructor-green-final.log`, exit 0; the expected injected error is checked). This is not an induced device fault. The host ownership test also passed; production-mode attention compilation and the Phase 5.11 scoped CUDA regressions passed. Evidence and test binary hashes are under `phase512.kATmqkqs/`. The final gateway was rebuilt after the fix; its hash is in `final-gateway.sha256`.

Next priority: integrate all persistent and temporary allocations, especially MoE and vision, with session ownership and event-backed per-consumer completion; connect cancellation and shutdown to that authority and test uncertain synchronization. The current scoped retention is not a substitute for that work.

A genuine uncertain transfer could also affect the lifetime of the host upload source; this regression does not establish that lifetime.
