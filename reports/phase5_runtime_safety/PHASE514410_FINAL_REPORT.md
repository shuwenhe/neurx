# Phase 5.14.4.10 — Production CUDA Resource Ownership Closure — Final Report

## Status: PARTIAL

Meaningful progress on allocation ownership closure. DeltaNet (fp32 and BF16),
MoEDecoderLayer wrapper, and `CudaResourceTransaction` vector API are now fully migrated.
`MoESession`, vision temporary buffers, and `AsyncWeightUpload` remain BLOCKED (see §12).

---

## 1. Executive Summary

Phase 5.14.4.10 migrated the remaining highest-priority persistent-allocation paths that
were left unregistered after Phase 5.14.4.9:

| Component | Allocations | Status |
|---|---|---|
| `HybridDecoderLayer::Impl` | 4 | PASS (Phase 5.14.4.9) |
| `Qwen35ModelSession::Impl` | 6 | PASS (Phase 5.14.4.9) |
| `MoEDecoderLayer::Impl` | 4 | **PASS (this phase)** |
| `DeltaNetSession::Impl` | 24 | **PASS (this phase)** |
| `DeltaNetBF16Session::Impl` | 25 | **PASS (this phase)** |
| `MoESession::Impl` | ~15 + cache | PARTIAL — not migrated |
| Vision temporary buffers | per-call RAII | TEMPORARY_SAFE — documented |
| `AsyncWeightUpload` | stream-ordered | STREAM_ORDERED_SAFE — documented |

All migrated components: registered with authoritative ledger, initialization leases,
per-forward consumer leases via `CudaResourceTransaction`, authorization scope enforcement,
quarantine-on-failure, quarantine-rejects-reset, destructor routes through ledger.

---

## 2. Git HEAD and Working-Tree Status

```
d229353d884aaee211cb51a95cf050ab5bbe3c5b  (fix:neurx)
```

Uncommitted working-tree modifications:

| File | Change |
|---|---|
| `backend/platform/cuda/hybrid_deltanet_cuda.cu` | Full DeltaNet FP32 migration (24 allocs) |
| `backend/platform/cuda/hybrid_deltanet_bf16.cu` | Full DeltaNet BF16 migration (25 allocs) |
| `backend/platform/cuda/hybrid_moe_layer.cu` | MoEDecoderLayer forward() transaction |

Untracked new files:

| File | Purpose |
|---|---|
| `tests/inference_server/phase514410_deltanet_ownership.cu` | DeltaNet ownership test |
| `tests/inference_server/phase514410_moe_layer_ownership.cu` | MoE layer ownership test |

The committed `d229353d` includes Phase 5.14.4.9 changes and the `MoEDecoderLayer::Impl`
struct/constructor/destructor migration; the forward() rewrite for MoE is in the uncommitted diff.

---

## 3. Allocation Inventory and Coverage

### 3.1 Migrated This Phase

#### `DeltaNetSession::Impl` — 24 persistent allocations

| Members | Category | Mode in forward() |
|---|---|---|
| wqkv, wz, wa, wb, wc, alog, dt, norm, wo (9) | Weight tensors | WRITE (conservative) |
| state, history (2) | Recurrent state | WRITE |
| x, raw_values, zs, as, bs, output, activated, q, k, core, gated, beta, decay (13) | Scratch | WRITE |

All 24 are:
- Registered via `register_allocation(…, persistent=true)` under `ledger_owner()` = `Impl*`
- Given an initialization `CudaResourceUse` lease (empty, WRITE) in `allocate()`
- Weight tensors additionally get a second upload lease in `weight()`
- State/history get a transaction lease in every `reset()` call
- All 24 get a transaction lease in every `forward()` call
- Destructor calls `release_all()` → routes through `ledger.release()` or `ledger.quarantine()`

#### `DeltaNetBF16Session::Impl` — 25 persistent allocations

Same structure as FP32. Additional `decay` allocation (float, separate from BF16). Template
`alloc<T>()` handles both `__nv_bfloat16*` and `float*` with the same ledger machinery.

#### `MoEDecoderLayer::Impl` — 4 persistent allocations

Identical pattern to `HybridDecoderLayer::Impl`. `weight`, `x`, `normed`, `out` as `float*`.
`forward()` uses 4 sequential `run()` lambdas each with a `CudaResourceTransaction`.

### 3.2 `CudaResourceTransaction` API Extension

Added `const std::vector<Request>&` constructor overload. The existing `initializer_list`
constructor now delegates to the vector overload. This enables the DeltaNet's 24-allocation
transaction without verbatim initializer syntax.

### 3.3 Previously Migrated (Phases 5.14.1–5.14.4.9)

`FullAttentionSession` KV/position/QKV/output buffers, `HybridDecoderLayer::Impl` (4),
`Qwen35ModelSession::Impl` (6).

### 3.4 Not Yet Migrated

#### `MoESession::Impl` (hybrid_moe_bf16.cu)

~15 static BF16/float buffers (router, shared_gate_w, shared_gate_proj, shared_up_proj,
shared_down_proj, x_bf16, expert_gate_up_bf16, expert_down_bf16, router_logits,
routed_output, shared_output, final_output, tmp_gate, tmp_up, tmp_scale) plus optional
decode-cache buffers (`cached_gate_up`, `cached_down`, `top_indices`, `top_weights`,
`first_down`). The session has a dynamic expert-eviction cache that calls `upload_into()`
at forward time (a `cudaMemcpy` H2D for each loaded expert). Migrating this requires
a session-level `forward()` that wraps all GPU submissions including the per-token expert
load. BLOCKED pending a dedicated sub-phase.

| Limitation | Detail |
|---|---|
| Dynamic expert cache | Cache evicts/loads experts at forward time; each load is a `cudaMemcpy` H2D |
| `cudaFree` for evicted experts | `Impl::~Impl()` calls raw `cudaFree` on all allocations |
| No cancellation gate | `MoESession::forward()` submits without scope check |
| `MoEDecoderLayer::forward()` does have a gate | Only the wrapper; the inner session does not |

#### Vision temporary buffers (qwen35_vision_*.cu)

All vision components use short-lived RAII `Buffer` structs that allocate on entry and free
on return. They are synchronous (each function ends with a D2H `cudaMemcpy` or
`cudaDeviceSynchronize`, ensuring GPU work is complete before the Buffer destructor calls
`cudaFree`). These are **TEMPORARY_SAFE_UNREGISTERED**:

| File | Pattern | Safety argument |
|---|---|---|
| `qwen35_vision_attention.cu` | RAII `Buffer` (cudaMalloc/cudaFree) | Synchronous D2H copy before destructor |
| `qwen35_vision_mlp.cu` | Local `float* dev` with finally block | cudaFree after D2H copy |
| `qwen35_vision_norm.cu` | RAII `Buffer` | Same |
| `qwen35_vision_patch.cu` | RAII `Buffer` | cudaDeviceSynchronize before return |
| `qwen35_vision_merger.cu` | Local `float* dev` | cudaFree after D2H copy |

Vision is called only during image prefill (infrequent); the synchronous model eliminates
in-flight GPU work at free time. These are candidates for future ledger migration.

#### `AsyncWeightUpload` (qwen35_async_upload.cu)

Uses `cudaMallocAsync`/`cudaFreeAsync` with explicit stream ordering (`cudaStreamWaitEvent`
before free). The `close()` method synchronizes all consumer streams before `cudaFreeAsync`.
This is **STREAM_ORDERED_SAFE**: the host and device ordering is explicit and verified before
any free. The allocation is not persistent (exists only for the upload window). Not registered
with the ledger; `cudaMallocAsync` is incompatible with the current ledger model.

---

## 4. CUDA Consumer-to-Lease Mapping

### 4.1 DeltaNetSession per-forward

One `CudaResourceTransaction` covering all 24 allocations (WRITE mode) wraps the entire
forward loop. All kernels, trace snapshots, and the final `cudaDeviceSynchronize` are inside
the submit lambda. `transaction.complete()` runs CUDA event synchronization.

### 4.2 DeltaNetSession reset()

`CudaResourceTransaction` covering `{state WRITE, history WRITE}`. Runs the memset/memcpy
and `cudaDeviceSynchronize` inside the submit lambda.

### 4.3 DeltaNetBF16Session per-forward

Same structure. The `upload(s.x, ...)` per-token H2D copy runs inside the submit lambda.

### 4.4 MoEDecoderLayer per-forward

4 sequential transactions: `{x W, weight R, normed W}` → `{normed R}` → `{out W, x R}` →
`{out R}`. Same `run()` helper as `HybridDecoderLayer`.

---

## 5. Event Ownership Analysis

The `CudaResourceTransaction` creates one `OwnedEvent` (`shared_ptr<CudaAllocationLedger::OwnedEvent>`)
per allocation per transaction. Event creation happens before `submit_transaction_group()`.

| Phase | State |
|---|---|
| Event created (before submit) | `Status::CREATED` |
| `cudaEventRecord()` succeeds | `Status::PUBLISHED` |
| `publish_group()` associates event with lease | Durable in ledger |
| `cudaEventSynchronize()` in `complete()` | `Status::COMPLETED`, then `cudaEventDestroy()` |

If `cudaEventRecord()` fails (e.g., `NEURX_TEST_GROUP_RECORD_FAILURE`), `submit()` throws
and `quarantine_group()` is called — all allocations are quarantined before the ledger lock
is released, preventing concurrent completion/release race. This is proven by the failure-
injection tests in both the DeltaNet and MoE layer ownership tests.

**Remaining unproven:** unpublished event handle lifetime when the transaction is abandoned
between event creation and `publish_group()`. The event is `shared_ptr`-managed and not
reachable from the ledger after quarantine; it is destroyed when the shared_ptr refcount
drops. This is a known limitation carried forward from Phase 5.14.4.8.

---

## 6. Authorization Coverage

| Path | Scope check | Authorization | Coverage |
|---|---|---|---|
| `FullAttentionSession::forward()` | ✓ | ✓ | PRODUCTION |
| `HybridDecoderLayer::forward()` (each `run()`) | ✓ | ✓ | PRODUCTION |
| `Qwen35ModelSession::run()` output head | ✓ | ✓ | PRODUCTION |
| `DeltaNetSession::forward()` | ✓ | ✓ | **NEW THIS PHASE** |
| `DeltaNetBF16Session::forward()` | ✓ | ✓ | **NEW THIS PHASE** |
| `MoEDecoderLayer::forward()` (each `run()`) | ✓ | ✓ | **NEW THIS PHASE** |
| `MoESession::forward()` | ✗ | ✗ | UNPROTECTED |
| Vision functions | n/a (synchronous) | n/a | TEMPORARY |
| `AsyncWeightUpload` | n/a (init only) | n/a | STREAM_ORDERED |

`MoESession::forward()` submits CUDA work without an authorization scope check. It is called
from `MoEDecoderLayer::forward()` between the first and second `run()` calls, i.e., after
the first cancellation check and before the third. A cancellation arriving between these
calls cannot prevent the `MoESession` GPU submission. This is a documented gap.

**Legacy bypass:** `NEURX_TEST_LEGACY_LEDGER_APIS` test-only methods remain unavailable in
production builds (verified by Phase 5.11 legacy-guard tests). No `submit_group()` path
exists for callers that bypass the transaction API.

---

## 7. Quarantine and Physical Resource Reclamation

### 7.1 Proven behaviors

| Scenario | Behavior | Verification |
|---|---|---|
| Event-record failure during DeltaNet forward | All 24 allocs quarantined; none freed | `phase514410_deltanet_ownership.cu` step 9 |
| `reset()` after quarantine | Throws "quarantined session" | `phase514410_deltanet_ownership.cu` step 10 |
| Destructor of quarantined session | Routes through `ledger.quarantine()`, not `cudaFree` | `phase514410_deltanet_ownership.cu` step 11 |
| Event-record failure during MoE layer forward | At least first-transaction allocs quarantined | `phase514410_moe_layer_ownership.cu` step 9 |
| Partial forward failure (second run quarantines) | Allocations from failed run quarantined | `phase514410_moe_layer_ownership.cu` |
| Clean session destruction | All allocs released via ledger | Both tests final step |

### 7.2 Physical drain

Quarantined allocations are logically retained in the ledger indefinitely. No physical drain
or reclaim path exists. Quarantined device memory accumulates in a process and is only freed
at process exit. This is the same BLOCKED limitation as Phase 5.14.4.8.

### 7.3 Shutdown safety

Quarantine → `cudaFree` is blocked (state != COMPLETED). Shutdown cannot silently free
memory that is still potentially in-flight. Failed sessions cannot reset without explicit
verification. These properties are verified by the ownership tests.

---

## 8. Failure-Injection Results

| Test | Injection | Result | Exit |
|---|---|---|---|
| `phase514410_deltanet_ownership` | `NEURX_TEST_GROUP_RECORD_FAILURE` | All 24 allocs quarantined; reset rejected; memory retained after destruction | 0 |
| `phase514410_moe_layer_ownership` | `NEURX_TEST_GROUP_RECORD_FAILURE` | ≥1 alloc quarantined; quarantined allocs retained after destruction | 0 |
| `phase51443_attention_transaction_failure` | Group publication failure | Quarantined and retained | 0 |
| `phase51444_attention_pending_reset` | Pending consumer blocks reset | Reset denied; reuse succeeds | 0 |
| `phase51445_attention_cancellation` | Pre-preparation / post-reservation cancellation | Retained; distinct generations | 0 |
| `phase51446_attention_commit` | Authorization-first / cancellation-first | One callback; quarantine after cancel | 0 |
| Phase 5.14.4.9 decoder ownership | `NEURX_TEST_GROUP_RECORD_FAILURE` | Quarantined; retained; reset denied | 0 |

---

## 9. Real-Model Inference Results

All tests used isolated binary `3f4bb769…` on model `Qwen3.6-35B-A3B`.
Installed production gateway (`b2d4ce05…`) was not modified.

| Test | Exit | Result |
|---|---|---|
| Multimodal image prefill | 0 | HTTP 200, 1-token |
| Text + multi-token SSE | 0 | HTTP 200 non-stream; SSE 200 with `[DONE]` |
| Decode cancel + recovery | 0 | 202 cancel; error SSE; 200 recovery |
| Model cancellation + queuing | 0 | 202; 409; 200 queued; 200 recovery |
| SSE disconnect + recovery | 0 | disconnect→cancelled; 200 recovery |

GPU admission verified before each test; only the gnome-remote-desktop-daemon occupied
compute resources. GPU memory reclaimed after each test.

---

## 10. Sanitizer Results

### ASan (scope guard, ASLR disabled)

```
g++ -O2 -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT \
    -fsanitize=address -fno-omit-frame-pointer \
    tests/inference_server/phase51448_attention_scope.cpp -o scope-asan
setarch $(uname -m) -R ./scope-asan
# PASS production denies missing scope and restores it after scoped authorization
# exit: 0
```

### TSan (scope guard, ASLR disabled)

```
g++ -O2 -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT \
    -fsanitize=thread \
    tests/inference_server/phase51448_attention_scope.cpp -o scope-tsan
setarch $(uname -m) -R ./scope-tsan
# PASS production denies missing scope and restores it after scoped authorization
# exit: 0 (ASLR must be disabled; without it, TSan reports unexpected memory mapping)
```

### Compute Sanitizer

```
timeout 45 setarch $(uname -m) -R compute-sanitizer --target-processes all \
  --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer \
  --tool memcheck --error-exitcode 99 /tmp/phase51449-numerics
# exit: 255 — BLOCKED
# "Target application terminated before first instrumented API call"
```

Identical to Phase 5.14.4.8 and 5.14.4.9. The injector cannot attach before the runtime's
first CUDA API call. Not a regression; not a PASS.

---

## 11. Binary SHA-256 Fingerprints

| File | SHA-256 |
|---|---|
| Isolated phase 5.14.4.10 gateway | `3f4bb7696559f14147420147873900b2a427f613a12d236b0cd638598d29d2de` |
| Installed production gateway (unchanged) | `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385` |
| `hybrid_moe_layer.cu` | `2c7764babae890e7adbcc3198f2656dd6feec67842f51026acc939ec32ef20b7` |
| `hybrid_deltanet_cuda.cu` | `3f94e74eef620cf7b0a6b788239959b7f8786a60c0cc7db6226d87f251a366ef` |
| `hybrid_deltanet_bf16.cu` | `a36dd6222fd72e1b0fdb5a29634f60cbfae6b15afeed15c1d1c2b655e32390b6` |
| `cuda_resource_use.cuh` | `cfe9b5c55acefa04bb4eebc1ca55ae40e49d1eec9c7376023de22c54d247a3bf` |
| `phase514410_deltanet_ownership.cu` | `b7ee8f87cfdbbc2c410d1d2e66d59e1614942a3faf8a44b8f84641625566953b` |
| `phase514410_moe_layer_ownership.cu` | `2301edd8997495f521e1906e0aad84ecc361d0dcb1c2e8b2339a80137f83e491` |

---

## 12. Remaining Risks and Blockers

### BLOCKED (unchanged from Phase 5.14.4.9 unless noted)

| Risk | Severity | Detail |
|---|---|---|
| `MoESession` unregistered | HIGH | 15+ persistent allocations, dynamic cache, no ledger registration, no cancellation scope |
| `MoESession::forward()` bypasses scope gate | HIGH | Called from `MoEDecoderLayer::forward()` between cancellation checks |
| Vision RAII buffers unregistered | LOW | Per-call temporaries; synchronous ordering makes raw `cudaFree` safe |
| `AsyncWeightUpload` unregistered | LOW | Stream-ordered lifecycle; `cudaMallocAsync` incompatible with current ledger model |
| Unpublished event handle ownership | MEDIUM | Event handle exists between creation and `publish_group()`; undiscoverable from ledger after quarantine |
| Physical drain not implemented | MEDIUM | Quarantined memory accumulates; released only at process exit |
| Compute Sanitizer BLOCKED | LOW | Injector cannot attach; not a regression |
| Build-wide authorization enforcement | MEDIUM | `MoESession` path not covered |
| Semantic inventory incomplete | MEDIUM | DeltaNet, MoE internals now partially audited; vision and async upload remain |

### NEW this phase

| Risk | Detail |
|---|---|
| `outstanding(owner)` can double-count | Heap reuse of `Impl*` address can cause `outstanding(owner)` to count prior-session quarantined allocations. Per-allocation ID checks avoid this; `outstanding()` is not used for correctness-critical checks. |
| DeltaNet quarantine does not free host-visible pointers | Quarantined allocations retain device memory; only freed at process exit or explicit future drain. This is by design. |

---

## 13. Exact Next-Phase Recommendations

**P0 — MoESession ledger migration (5.14.4.11)**
- Register all `MoESession::Impl` static allocations with the ledger
- Migrate `Impl::~Impl()` to `release_all()` via ledger
- Add cancellation scope check to `MoESession::forward()`
- Wrap static-allocation GPU submissions in `CudaResourceTransaction`
- Handle dynamic expert cache: register/release cache buffers via ledger;
  expert eviction must route through ledger `release()`
- Write `phase514411_moe_session_ownership.cu` ownership test

**P1 — Unpublished event handle durability (5.14.4.12)**
- Audit the gap between `cudaEventCreateWithFlags` and `publish_group()`
- Prove or enumerate scenarios where the event handle can be destroyed
  before all dependent streams finish

**P1 — `MoESession` cancellation gate integration (5.14.4.11)**
- `MoEDecoderLayer::forward()` currently calls `MoESession::forward()` between
  the first and second `run()` lambda. After MoESession is migrated, its
  `forward()` must also check/authorize the submission.

**P2 — Vision temporary buffer registration (5.14.5+)**
- Currently safe due to synchronous ordering. Future async vision inference
  would require ledger tracking.

**P2 — Physical drain (future)**
- Implement a session-level `drain()` that waits for all events, then releases
  quarantined allocations.

**P2 — Compute Sanitizer environment resolution (5.14.5+)**
- Determine if `--injection-path` alternative resolves the init failure.

---

## Validation Summary

| Test | Command | Exit | Result |
|---|---|---|---|
| DeltaNet ownership | `phase514410_deltanet_ownership` | 0 | PASS |
| MoE layer ownership | `phase514410_moe_layer_ownership` | 0 | PASS |
| Phase 5.14.4.9 decoder regression | `phase51449_decoder_ownership` | 0 | PASS |
| Phase 5.10 regression | `phase510_run.sh` | 0 | PASS |
| Phase 5.11 regression | `phase511_run.sh` | 0 | PASS |
| Phase 5.14.4.3 attention tx failure | 0 | PASS |
| Phase 5.14.4.4 attention pending reset | 0 | PASS |
| Phase 5.14.4.5 attention cancellation | 0 | PASS |
| Phase 5.14.4.6 authorization commit | 0 | PASS |
| ASan scope guard | 0 | PASS |
| TSan scope guard | 0 | PASS |
| Compute Sanitizer | 255 | BLOCKED |
| Image inference | 0 | PASS |
| Text + SSE inference | 0 | PASS |
| Decode cancel + recovery | 0 | PASS |
| Model cancel + queuing | 0 | PASS |
| SSE disconnect + recovery | 0 | PASS |
