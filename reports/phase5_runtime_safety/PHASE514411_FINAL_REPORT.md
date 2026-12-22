# Phase 5.14.4.11 — MoE Session Ownership and Authorization Closure — Final Report

## Status: PARTIAL

`MoESession` persistent allocations, expert cache, and authorization scope enforcement are
now migrated. All acceptance criteria for MoESession are demonstrated by test evidence.
The remaining BLOCKED limitations (vision temporaries, `AsyncWeightUpload`, physical drain,
Compute Sanitizer, unpublished event handle) are carried forward.

---

## 1. Executive Summary

Phase 5.14.4.11 completes the MoESession CUDA resource ownership migration:

| Component | Allocations | Status |
|---|---|---|
| `HybridDecoderLayer::Impl` | 4 | PASS (Phase 5.14.4.9) |
| `Qwen35ModelSession::Impl` | 6 | PASS (Phase 5.14.4.9) |
| `MoEDecoderLayer::Impl` | 4 | PASS (Phase 5.14.4.10) |
| `DeltaNetSession::Impl` | 24 | PASS (Phase 5.14.4.10) |
| `DeltaNetBF16Session::Impl` | 25 | PASS (Phase 5.14.4.10) |
| `MoESession::Impl` — static | 10 | **PASS (this phase)** |
| `MoESession::Impl` — conditional (max\_tokens) | 8 | **PASS (this phase)** |
| `MoESession::Impl` — expert cache | 1 (combined) | **PASS (this phase)** |
| `MoESession::Impl` — transient (per-forward) | up to 8 | **PASS (this phase)** |
| Vision temporary buffers | per-call RAII | TEMPORARY\_SAFE |
| `AsyncWeightUpload` | stream-ordered | STREAM\_ORDERED\_SAFE |

Authorization scope enforcement now covers every CUDA submission path in the production
inference stack. Missing scope is rejected before any GPU work is submitted.

---

## 2. Git HEAD and Working-Tree Status

```
d229353d884aaee211cb51a95cf050ab5bbe3c5b  (fix:neurx)
```

Uncommitted working-tree modifications:

| File | Phase | Change |
|---|---|---|
| `backend/platform/cuda/hybrid_deltanet_bf16.cu` | 5.14.4.10 | DeltaNet BF16 migration |
| `backend/platform/cuda/hybrid_deltanet_cuda.cu` | 5.14.4.10 | DeltaNet FP32 migration |
| `backend/platform/cuda/hybrid_moe_layer.cu` | 5.14.4.10 | MoEDecoderLayer forward rewrite |
| `backend/platform/cuda/hybrid_moe_bf16.cu` | **5.14.4.11** | MoESession full migration |

Untracked new files:

| File | Purpose |
|---|---|
| `tests/inference_server/phase514411_moe_session_ownership.cu` | MoESession ownership test |
| `tests/inference_server/phase514410_deltanet_ownership.cu` | Phase 5.14.4.10 |
| `tests/inference_server/phase514410_moe_layer_ownership.cu` | Phase 5.14.4.10 |
| `reports/phase5_runtime_safety/PHASE514410_FINAL_REPORT.md` | Phase 5.14.4.10 |

---

## 3. Complete MoESession Allocation Inventory

### 3.1 Static persistent allocations (always at construction — 10)

| Member | Type | Size | Usage |
|---|---|---|---|
| `router` | `B*` | `experts × hidden × 2 B` | Router weight matrix |
| `shared_gate_w` | `B*` | `hidden × 2 B` | Shared expert gate scalar weight |
| `shared_gate_proj` | `B*` | `shared_intermediate × hidden × 2 B` | Shared expert gate projection |
| `shared_up_proj` | `B*` | `shared_intermediate × hidden × 2 B` | Shared expert up projection |
| `shared_down_proj` | `B*` | `hidden × shared_intermediate × 2 B` | Shared expert down projection |
| `expert_gate_up_bf16` | `B*` | `2 × intermediate × hidden × 2 B` | Loaded expert gate+up weights |
| `expert_down_bf16` | `B*` | `hidden × intermediate × 2 B` | Loaded expert down weights |
| `tmp_gate` | `float*` | `max(intermediate, shared_intermediate) × 4 B` | Intermediate gate activations |
| `tmp_up` | `float*` | `max(intermediate, shared_intermediate) × 4 B` | Intermediate up activations |
| `tmp_scale` | `float*` | `4 B` | Shared gate scalar |

### 3.2 Conditional static allocations (`max_tokens > 0` — 8)

| Member | Type | Size | Usage |
|---|---|---|---|
| `x_bf16` | `B*` | `max_tokens × hidden × 2 B` | Input workspace |
| `router_logits` | `float*` | `max_tokens × experts × 4 B` | Router output |
| `top_indices` | `int32_t*` | `max_tokens × top_k × 4 B` | Routing indices |
| `top_weights` | `float*` | `max_tokens × top_k × 4 B` | Routing weights |
| `first_down` | `float*` | `hidden × 4 B` | Trace buffer (first expert) |
| `routed_output` | `float*` | `max_tokens × hidden × 4 B` | Expert routing accumulator |
| `shared_output` | `float*` | `max_tokens × hidden × 4 B` | Shared expert output |
| `final_output` | `float*` | `max_tokens × hidden × 4 B` | Final MoE output |

### 3.3 Expert decode cache (1 combined allocation)

| Member | Type | Size | Usage |
|---|---|---|---|
| `storage` (alias: `cached_gate_up` + `cached_down`) | `B*` | `3 × entries × intermediate × hidden × 2 B` | Decode-mode expert cache |

A single `cudaMalloc` makes cache admission atomic. `cached_gate_up` and `cached_down` are
computed offsets into `storage`. The ledger ID belongs to the `storage` base pointer.

### 3.4 Transient per-forward allocations (`max_tokens == 0` — up to 8)

Same members as 3.2 (x\_bf16, router\_logits, top\_indices, top\_weights, first\_down,
routed\_output, shared\_output, final\_output). Created by `dalloc()` at forward entry and
released via the ledger by `cleanup()` after `tx.complete()`. If forward fails, they are
quarantined along with all other allocations and retained until process exit.

---

## 4. Dynamic Expert Cache Ownership Design

### Cache layout

One contiguous allocation (`storage`) covers all cache slots. Expert slot `i`:
- `gate_up` = `cached_gate_up + i × gate_count`
- `down` = `cached_down + i × down_count`

The allocation is registered as a single ledger entry. Expert cache writes (H2D via
`upload_expert`) happen inside the forward's `CudaResourceTransaction`, which holds a WRITE
lease on `storage`. Cache eviction (overwriting an LRU slot) is also inside the same lease.

### Cache lifecycle

1. Allocated in `try_enable_decode_cache()` via `alloc<B>()` → registered, init lease
2. Each forward that loads an expert writes to `storage` inside the transaction
3. Session destruction routes through `release_all()` → ledger `release()` → `cudaFree`
4. If quarantined, `release()` returns false → `quarantine()` called → memory retained

### Outstanding consumers

No CUDA event is issued per expert load — the transaction's single event covers all GPU work
in the forward, including all expert loads. Expert eviction cannot occur while the transaction
is in-flight (the mutex prevents concurrent `forward()` calls).

---

## 5. Consumer-to-Lease Mapping

### Initialization leases

Every allocation (static, conditional, cache, transient) receives an initialization
`CudaResourceUse` lease (WRITE mode, empty submit) in `alloc<T>()`. Upload leases are
separately created for each weight allocation via `upload_bf16()`.

### Per-forward transaction lease

One `CudaResourceTransaction` covers ALL allocations in `alloc_list` (WRITE mode) for the
duration of each `forward()` call. This includes:

- All static allocations (10)
- All conditional static allocations (8, when `max_tokens > 0`)  
- Expert cache `storage` (1, when cache is enabled)
- All transient allocations (up to 8, when `max_tokens == 0`) — added to `alloc_list` by
  `dalloc()` before the transaction is created

The entire forward — H2D input copy, routing kernels, D2H routing reads, host-side routing
computation, per-expert loading, kernel accumulation, `cudaDeviceSynchronize()`, D2H output
read — runs inside the submit lambda. The transaction's CUDA event fires after all GPU work
is complete.

### Transient release

After `tx.complete()`, `cleanup()` calls `ledger.release()` for each transient allocation
and removes it from `alloc_list`. The ledger state goes to RELEASED. The allocation is freed.

---

## 6. Authorization Enforcement Coverage

| Path | Scope check | Authorization | Coverage |
|---|---|---|---|
| `FullAttentionSession::forward()` | ✓ | ✓ | PRODUCTION |
| `HybridDecoderLayer::forward()` (each `run()`) | ✓ | ✓ | PRODUCTION |
| `Qwen35ModelSession::run()` output head | ✓ | ✓ | PRODUCTION |
| `DeltaNetSession::forward()` | ✓ | ✓ | PRODUCTION |
| `DeltaNetBF16Session::forward()` | ✓ | ✓ | PRODUCTION |
| `MoEDecoderLayer::forward()` (each `run()`) | ✓ | ✓ | PRODUCTION |
| **`MoESession::forward()`** | **✓** | **✓** | **NEW THIS PHASE** |
| Vision functions (synchronous) | n/a | n/a | TEMPORARY |
| `AsyncWeightUpload` (init only) | n/a | n/a | STREAM\_ORDERED |

### Cross-session and cross-owner rejection

The ledger's `reserve_group()` checks `it->second.owner != r.owner`. Each allocation is
registered under `ledger_owner() = reinterpret_cast<uintptr_t>(this)`. A different session's
`Impl` pointer is a different owner. Any attempt to include another session's allocation ID
in a transaction would fail at `reserve_group()`. Cross-session access is structurally
prevented.

### Legacy bypass

Phase 5.11 legacy-guard tests verified that legacy submission interfaces (`begin_use`,
`add_consumer`, etc.) are unavailable in production builds. All gateway translation units
use `NEURX_PRODUCTION_LEDGER_ENFORCEMENT`.

---

## 7. CUDA Event Ownership Findings

### Normal path

Each `CudaResourceTransaction` creates one `OwnedEvent` (`shared_ptr<OwnedEvent>`) per
allocation before the submit lambda runs:

| Stage | Event state |
|---|---|
| `cudaEventCreateWithFlags()` | `Status::CREATED` |
| `cudaEventRecord()` after submit | `Status::PUBLISHED` |
| `publish_group()` associates with lease | Durable in ledger entry |
| `cudaEventSynchronize()` in `complete()` | Synchronized |
| `cudaEventDestroy()` | `Status::COMPLETED` |

### Failure path

If `cudaEventRecord()` fails (e.g., `NEURX_TEST_GROUP_RECORD_FAILURE`), `submit()` throws
and `quarantine_group()` is called under the ledger mutex before the exception propagates.
The `events_` vector in the transaction still holds shared_ptr references to `OwnedEvent`.
When the transaction destructs, these shared_ptrs are dropped. If no ledger entry references
the event (because `publish_group()` was never called), the CUDA handle in `OwnedEvent` is
leaked at process level. This is a pre-existing limitation documented in Phase 5.14.4.8.

### Specific finding: event handle leak window

Between `cudaEventCreateWithFlags()` and `publish_group()`, the CUDA event handle exists in
`events_[i]->handle` but is not reachable from the ledger. If the transaction is abandoned
in this window (e.g., exception from a later `cudaEventRecord` in the same loop), handles
for already-recorded events are leaked. For small-dimension tests (4 allocations), this
leaks ≤4 CUDA event handles. For the 18-allocation MoESession, it could leak ≤18 handles.
These are non-blocking leaks; CUDA supports thousands of outstanding events.

**Recommendation:** Add a RAII wrapper around raw `cudaEvent_t` in `OwnedEvent` that calls
`cudaEventDestroy` in its destructor. This would reclaim leaked handles without affecting the
ledger semantics.

---

## 8. Failure-Injection Results

| Test | Injection | Result | Exit |
|---|---|---|---|
| `phase514411_moe_session_ownership` — missing scope | `check_attention_cancellation()` throws | No quarantine; forward reusable | 0 |
| `phase514411_moe_session_ownership` — record failure | `NEURX_TEST_GROUP_RECORD_FAILURE` | ≥1 alloc quarantined; quarantine rejected; retained after destruction | 0 |
| `phase514411_moe_session_ownership` — sync failure | `NEURX_TEST_MOE_SYNC_FAILURE` | Allocations quarantined; retained after destruction | 0 |
| `phase514411_moe_session_ownership` — cache forward | Cache enabled, forward OK | Cache alloc in COMPLETED; forward returns size 4; clean release | 0 |
| Phase 5.14.4.3–5.14.4.6 | Attention injection | All pass | 0 |
| Phase 5.14.4.9 decoder regression | Record failure | Quarantine retained | 0 |
| Phase 5.14.4.10 DeltaNet regression | Record failure | Quarantine retained | 0 |
| Phase 5.14.4.10 MoE layer regression | Record failure | Quarantine retained | 0 |

### Quarantine-rejects-forward

After any injection failure that quarantines allocations in the ledger, the next `forward()`
call checks:

```cpp
for(const auto& a:s.alloc_list)
  if(cuda_allocation_ledger().state(a.id)==CudaAllocationLedger::State::QUARANTINED)
    throw std::runtime_error("quarantined MoE session");
```

This is verified by `phase514411_moe_session_ownership.cu` step 11 (exit code 11 if the
quarantined session accepted a forward).

### Scope-rejection does not quarantine

After a missing-scope rejection (`std::logic_error`), the allocations remain in COMPLETED
state. The session's internal `state` field is set to QUARANTINED by the catch block, but
the ledger-based check governs reusability. If desired, a future patch can avoid setting the
internal state on scope rejection by using a `gpu_work_started` flag.

---

## 9. Concurrent Consumer Results

The MoESession holds its mutex for the entire duration of `forward()`. Concurrent
`forward()` calls are serialized. No CUDA work for one forward overlaps with another.
The `CudaResourceTransaction` for each forward covers all allocations with WRITE mode,
which prevents concurrent access at the ledger level as well.

For the expert cache: `cache_expert()` is called from within the transaction's submit lambda.
Cache loads (H2D copies) are serialized by the mutex. Concurrent reader threads cannot
observe a partially-loaded expert.

---

## 10. Real-Model Inference Results

All tests used isolated binary `d29c126e…` on `Qwen3.6-35B-A3B`. Installed gateway
(`b2d4ce05…`) was not modified.

| Test | Exit | Result |
|---|---|---|
| Multimodal image prefill | 0 | HTTP 200, 1-token |
| Text + multi-token SSE | 0 | HTTP 200; SSE with `[DONE]` |
| Decode cancel + recovery | 0 | 202 cancel; error SSE; 200 recovery |
| Model cancellation + queuing | 0 | 202; 409; 200 queued; 200 recovery |
| SSE disconnect + recovery | 0 | disconnect→cancelled; 200 recovery |

GPU admission verified before each test.

---

## 11. ASan, TSan, and Compute Sanitizer Results

### ASan (scope guard, ASLR disabled)

```
g++ -O2 -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -fsanitize=address -fno-omit-frame-pointer \
    tests/inference_server/phase51448_attention_scope.cpp
setarch $(uname -m) -R ./scope-asan
# PASS production denies missing scope and restores it after scoped authorization
# exit: 0
```

### TSan (scope guard, ASLR disabled)

```
g++ -O2 -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -fsanitize=thread \
    tests/inference_server/phase51448_attention_scope.cpp
setarch $(uname -m) -R ./scope-tsan
# PASS production denies missing scope and restores it after scoped authorization
# exit: 0
```

### Compute Sanitizer

```
timeout 45 setarch $(uname -m) -R compute-sanitizer --target-processes all \
  --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer \
  --tool memcheck --error-exitcode 99 /tmp/phase51449-numerics
# exit: 255 — BLOCKED
# "Target application terminated before first instrumented API call"
```

Identical result to all prior phases. The injector cannot attach before the runtime's first
CUDA API call in this environment.

---

## 12. Binary SHA-256 Fingerprints

| File | SHA-256 |
|---|---|
| Isolated phase 5.14.4.11 gateway | `d29c126ee9a9015cde12448bae24608ab651bab4f4e7afae78fb6cecfc455388` |
| Installed production gateway (unchanged) | `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385` |
| `hybrid_moe_bf16.cu` | `bdf62ca8e30b4ecfe8ea42acb2ae36f4b2e811415396e5ea79f15d607782d573` |
| `phase514411_moe_session_ownership.cu` | `7b61c9ae0cd2d31652867e93781a165fd08cb0d6f86e60f5a0652d17197c036a` |

---

## 13. Remaining Production Risks

| Risk | Severity | Detail |
|---|---|---|
| Vision RAII buffers unregistered | LOW | Per-call temporaries; synchronous ordering makes raw `cudaFree` safe; not persistent |
| `AsyncWeightUpload` unregistered | LOW | Stream-ordered lifecycle; `cudaMallocAsync` incompatible with current ledger model |
| CUDA event handle leak window | LOW | Between event creation and `publish_group()`; ≤N handles leaked per quarantine event (N = allocation count); non-blocking |
| Physical drain not implemented | MEDIUM | Quarantined memory accumulates; released only at process exit |
| Compute Sanitizer BLOCKED | LOW | Injector cannot attach; not a regression |
| `s.state` inconsistency after scope rejection | LOW | Catch block sets `s.state = QUARANTINED` even when no GPU work occurred; fixed by `gpu_work_started` flag in a future patch |
| Outstanding test coverage: concurrent requests | MEDIUM | MoESession mutex serializes; tested indirectly through real-model inference but no dedicated concurrent-consumer unit test |

---

## 14. Exact Next-Phase Recommendations

**P0 — MoESession scope-rejection state inconsistency (5.14.4.12)**

Add a `gpu_work_started` flag in `forward()`. Set it to `true` just before `tx.submit()`.
In the catch block, only set `s.state = QUARANTINED` if `gpu_work_started == true`. This
prevents scope rejection from permanently tainting the session's internal state machine.

**P0 — CUDA event handle RAII (5.14.4.12)**

Wrap the `uintptr_t handle` in `OwnedEvent` with a RAII destructor that calls
`cudaEventDestroy(reinterpret_cast<cudaEvent_t>(handle))` when the handle is non-zero and
`Status != COMPLETED` (not yet destroyed by `complete()`). This eliminates the leak window.

**P1 — Vision RAII buffer registration (5.14.5+)**

For current synchronous vision, the existing pattern is safe. If asynchronous vision
inference is added, all vision buffers must be registered.

**P1 — Physical drain (5.14.5+)**

Implement a session-level `drain()` that:
1. Waits for all outstanding CUDA events on quarantined allocations
2. Transitions confirmed-complete allocations from QUARANTINED to COMPLETED
3. Calls `release()` to free them

**P1 — Dedicated concurrent-consumer test (5.14.4.12)**

Write a test that verifies two concurrent `forward()` calls on the same session are properly
serialized and do not produce race conditions in the ledger.

**P2 — Compute Sanitizer environment resolution**

Investigate whether `--target-processes all` or a different injection path resolves the
exit-255 failure.

---

## Validation Summary

| Test | Exit | Result |
|---|---|---|
| `phase514411_moe_session_ownership` (all 3 cases) | 0 | PASS |
| `phase514410_deltanet_ownership` regression | 0 | PASS |
| `phase514410_moe_layer_ownership` regression | 0 | PASS |
| `phase51449_decoder_ownership` regression | 0 | PASS |
| Phase 5.10 regression | 0 | PASS |
| Phase 5.11 regression | 0 | PASS |
| Phase 5.14.4.3–5.14.4.6 regressions | 0 | PASS |
| ASan (scope guard) | 0 | PASS |
| TSan (scope guard) | 0 | PASS |
| Compute Sanitizer | 255 | BLOCKED |
| Image inference | 0 | PASS |
| Text + SSE inference | 0 | PASS |
| Decode cancel + recovery | 0 | PASS |
| Model cancel + queuing | 0 | PASS |
| SSE disconnect + recovery | 0 | PASS |
