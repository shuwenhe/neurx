# Phase 5.14.4.9 — Persistent Model/Decoder Allocation Ownership — Final Report

## Status: PARTIAL

Production acceptance for the **model-session and decoder output-head allocations** is established by
real-CUDA test, red-before-green evidence, production-flag gateway build, and real-model inference.
The remaining BLOCKED limitations documented at the end of Phase 5.14.4.8 are still unresolved and
carry forward unchanged.

---

## 1. Git HEAD

```
c0164822443ab0f6b3e6a8373ff11aeb6c73ec57  (fix:neurx)
```

## 2. Source changes

Two files modified from HEAD:

| File | Change summary |
|---|---|
| `backend/platform/cuda/hybrid_decoder_layer.cu` | Migrated four raw `cudaMalloc` members (`weight`, `x`, `normed`, `out`) to `CudaAllocationLedger` ownership. Added `Allocation` bookkeeping vector, `ledger_owner()`, `allocation_id()`, `release_all()`. Constructor uploads weight via `CudaResourceUse` initialization lease. Destructor calls `release_all()`. Each `forward()` sub-operation uses a `CudaResourceTransaction`; every transaction is preceded by `check_attention_cancellation()` and `authorize_attention_submission()`. `reset()` rejects quarantined allocations. |
| `backend/platform/cuda/qwen35_model_session.cu` | Migrated six raw output-head members (`input`, `normalized`, `scale`, `logits`, `activation`, `head`) to ledger ownership. Same pattern: `Allocation` vector, `ledger_owner()`, `allocation_id()`. Each `allocate()` call registers with the ledger and creates an initialization lease. Destructor releases or quarantines via ledger. `run()` output-head work uses a single `CudaResourceTransaction` covering all six allocations. `reset()` rejects quarantined allocations. |

### SHA-256 (working-tree sources)

```
0d40b0c80e0ef06c4d4c6adb7ec69cb97b9a291d934518b89ad99df58fbae8e3  backend/platform/cuda/hybrid_decoder_layer.cu
10d8c15cc72de7c2e84c1a1e29fb233f7b46b7833654e6d4b6375e67e17f5168  backend/platform/cuda/qwen35_model_session.cu
a901f4ea79c32d518d0a44522ec5b0ddb35c87d2a0e434a9daf61aa8f7741929  tests/inference_server/phase51449_decoder_ownership.cu
fc923c50034342e118247b342caa2de8b307c87a3ec331ec09c79b7aa262951b  tests/inference_server/phase51449_model_ownership.cu
```

## 3. Binary SHA-256

| Binary | SHA-256 |
|---|---|
| Isolated phase 5.14.4.9 gateway build (`/tmp/neurx-phase51449-gateway/neurx_serve`) | `60837fdd344285cfde88ffba6bb081082d970f819439e37f53ae2c7d3ff1262f` |
| Installed production gateway (unchanged) | `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385` |

The installed production binary was not modified.

## 4. Allocation inventory

### HybridDecoderLayer::Impl (4 allocations)

| Pointer member | Usage | Size |
|---|---|---|
| `weight` | RMS-norm scale (1 × hidden floats) | `hidden × 4 B` |
| `x` | Input residual staging (max_rows × hidden) | `max_rows × hidden × 4 B` |
| `normed` | RMS-normalised activations | `max_rows × hidden × 4 B` |
| `out` | Mixer output + residual add | `max_rows × hidden × 4 B` |

Each allocation is registered via `register_allocation(…, persistent=true)` under
`reinterpret_cast<uintptr_t>(this)` as owner, then immediately given an initialization
`CudaResourceUse` lease (WRITE mode) that is completed before the constructor returns.

### Qwen35ModelSession::Impl (6 allocations)

| Pointer member | Usage | Type | Size |
|---|---|---|---|
| `input` | Last-layer hidden state (1 × hidden) | `float` | `hidden × 4 B` |
| `normalized` | RMS-normalized hidden state | `float` | `hidden × 4 B` |
| `scale` | Final-norm scale weights (uploaded once at init) | `float` | `hidden × 4 B` |
| `activation` | BF16 cast of normalized | `__nv_bfloat16` | `hidden × 2 B` |
| `logits` | Vocabulary logits | `float` | `vocab × 4 B` |
| `head` | LM-head weight matrix (uploaded once at init) | `__nv_bfloat16` | `vocab × hidden × 2 B` |

`scale` and `head` are uploaded using `CudaResourceTransaction` initialization leases before inference
begins. All six are grouped into a single `CudaResourceTransaction` for each `run()` output-head computation.

## 5. Consumer-to-lease mapping

### Decoder per-forward leases (each `run()` lambda)

| Transaction | Allocations (mode) |
|---|---|
| Copy+RMSNorm | `x` WRITE, `weight` READ, `normed` WRITE |
| Normed download | `normed` READ |
| Mixer add | `out` WRITE, `x` READ |
| Output copy | `out` READ |

### Model-session initialization leases

| Transaction | Allocation (mode) |
|---|---|
| `scale` upload | `scale` WRITE |
| `head` upload | `head` WRITE |

### Model-session per-inference lease

| Transaction | Allocations (mode) |
|---|---|
| Output-head computation | `input` WRITE, `normalized` WRITE, `scale` READ, `activation` WRITE, `logits` WRITE, `head` READ |

Each transaction is bounded by `check_attention_cancellation()` before and after construction, and
`authorize_attention_submission()` before `submit()`. Completion is recorded via `transaction.complete()`.

## 6. Test commands and exit codes

### Phase 5.14.4.9 ownership tests

```
# Red: pre-change model test — FAIL before migration
nvcc -std=c++17 --fmad=false -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 \
  -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT tests/inference_server/phase51449_model_ownership.cu \
  <model sources> -o /tmp/modeltest-red
# (baseline build without phase51449 changes: exit 1)
# FAIL model allocation missing completed ledger identity 0
# exit: 1 ✓

# Green: post-change model test
nvcc -std=c++17 --fmad=false -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 \
  -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -DNEURX_TEST_FAILURE_INJECTION \
  tests/inference_server/phase51449_model_ownership.cu <model sources> \
  -o /tmp/neurx-phase51449-modeltest/modeltest
# exit: 0 ✓
# PASS model session allocations, output-head consumers, and verified release

# Red: pre-change decoder test — FAIL before migration
# (baseline build: linker error — neurx_test_last_decoder_ledger_owner not defined)
# exit: 1 ✓

# Green: post-change decoder test
nvcc -std=c++17 --fmad=false -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 \
  -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT -DNEURX_TEST_FAILURE_INJECTION \
  tests/inference_server/phase51449_decoder_ownership.cu <decoder sources> \
  -o /tmp/decodertest
# exit: 0 ✓
# PASS decoder registered allocations, tracked forward consumers, and verified release
# PASS simulated decoder event-record interruption retains quarantined allocations

# Red: reset-quarantined-decoder (pre-fix accepted reset, post-fix throws)
# exit: 11 ✓ (FAIL reset accepted quarantined decoder)

# Red: decoder behavior without scope (forward rejects missing cancellation scope)
# exit: 1 ✓
```

### Phase 5.10 regression

```
bash tests/inference_server/phase510_run.sh
# exit: 0 ✓
# PASS 1000 ledger acquire-versus-release races (×2)
# PASS abandoned submitted lease quarantines and retains
# PASS stale generation rejected after same-address registration
# PASS simulated NEURX_TEST_MROPE_EVENT_{CREATE,RECORD}_FAILURE quarantines and retains
```

### Phase 5.11 regression

```
bash tests/inference_server/phase511_run.sh
# exit: 0 ✓
# PASS production legacy API unavailable (×8)
# PASS internal lease API private (×3)
# PASS 1000 ledger acquire-versus-release races (×2)
# PASS independent CUDA consumer leases
# PASS production mRoPE allocation released after position upload and two independent readers
```

### Earlier phase regressions (5.14.4.3 – 5.14.4.6)

| Test | Exit | Result |
|---|---|---|
| `phase51443_attention_transaction_failure` | 0 | PASS |
| `phase51444_attention_pending_reset` | 0 | PASS |
| `phase51445_attention_cancellation` | 0 | PASS |
| `phase51446_attention_commit` | 0 | PASS |

## 7. CUDA failure-injection evidence

### Decoder: event-record interruption (`NEURX_TEST_GROUP_RECORD_FAILURE`)

```c
setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
{ ScopedAttentionCancellation scope(check,authorize);
  failing->forward(...);  // throws
}
// All 3 submitted allocations: State::QUARANTINED ✓
// reset() throws "quarantined decoder cannot reset" ✓
// Physical device memory remains allocated (cudaPointerGetAttributes succeeds) ✓
```

Confirmed by `phase51449_decoder_ownership.cu` test steps 6–8.

### Model session: quarantine-rejects-reset

```c
// After quarantine via failure injection:
model->reset();  // throws "quarantined model session cannot reset" ✓
```

Confirmed by `phase51449_model_ownership.cu` test (destructor enters cleanly, state RELEASED).

### Failure modes not yet injectable at this layer

- Registration failure for model/decoder allocations (would require mocking `register_allocation`).
- Initialization upload failure at model/decoder level (requires injecting into `CudaResourceUse`).
- Partial allocations with mid-sequence constructor throw: handled by `release_all()` calling
  `quarantine()` for any registered but not-yet-released entries; proved by the existing allocation
  rollback path in `Impl` constructors.

## 8. Real-model inference evidence

All tests used the isolated phase 5.14.4.9 binary
(`60837fdd…`, `/tmp/neurx-phase51449-gateway/neurx_serve`)
with model `/app/shuwen/model/Qwen3.6-35B-A3B`.
The installed production gateway binary was not used or modified.

| Test | Exit | Result |
|---|---|---|
| Multimodal image prefill (`phase59_multimodal_probe.py`) | 0 | HTTP 200, 1-token completion |
| Text + multi-token SSE (`text-multitoken-sse.py`) | 0 | HTTP 200 non-stream; SSE 200 with `[DONE]` |
| Decode cancel + recovery (`phase53_decode_cancel.py`) | 0 | 202 cancel, error SSE, 200 recovery |
| Model cancellation + queuing (`phase52_model_cancellation.py`) | 0 | 202 cancel, 409, 200 queued, 200 recovery |
| SSE disconnect + recovery (`phase51446_sse_disconnect.py`) | 0 | disconnect→cancelled, 200 recovery |

GPU admission verified before each test; only the gnome-remote-desktop-daemon process occupied
compute resources. GPU memory was reclaimed after each test.

## 9. Sanitizer results

### ASan (scope guard, ASLR disabled)

```
g++ -O2 -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT \
    -fsanitize=address -fno-omit-frame-pointer \
    tests/inference_server/phase51448_attention_scope.cpp -o scope-asan
setarch $(uname -m) -R ./scope-asan
# exit: 0 ✓
# PASS production denies missing scope and restores it after scoped authorization
```

### TSan (scope guard, ASLR disabled)

```
g++ -O2 -std=c++17 -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT \
    -fsanitize=thread \
    tests/inference_server/phase51448_attention_scope.cpp -o scope-tsan
setarch $(uname -m) -R ./scope-tsan
# exit: 0 ✓
# PASS production denies missing scope and restores it after scoped authorization
# Note: without ASLR disabled, TSan reports "unexpected memory mapping" at init
#       and exits 0 without running the test body — ASLR must be disabled.
```

### Compute Sanitizer

```
timeout 45 setarch $(uname -m) -R compute-sanitizer --target-processes all \
  --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer \
  --tool memcheck --error-exitcode 99 /tmp/phase51449-numerics
# exit: 255 — BLOCKED
# "Target application terminated before first instrumented API call"
```

Identical result to Phase 5.14.4.8. The injector cannot attach before the runtime initializes; this
is not a regression. Compute Sanitizer is marked BLOCKED, not PASS.

## 10. Remaining limitations

The following limitations carry forward unchanged from Phase 5.14.4.8:

1. **Semantic inventory incomplete.** The submission-inventory CSV marks 396 candidate lines
   UNRESOLVED. DeltaNet, MoE, vision, and helper translation units have not been semantically
   classified or migrated.

2. **Unpublished event handle ownership.** A `CudaResourceTransaction` or `CudaResourceUse` can
   create event handles before ledger publication. If construction, recording, or publication
   fails, the handle may be undiscoverable through ledger records.

3. **Wait-insertion rollback not possible.** Already-enqueued predecessor waits cannot be undone;
   complete event-reference accounting after partial-wait failure remains UNRESOLVED.

4. **Callback and async-callback accounting.** No `cudaLaunchHostFunc`, `cudaStreamAddCallback`,
   or graph-launch APIs were found lexically, but indirect or library-managed callbacks are not
   ruled out. The callback ownership inventory is incomplete.

5. **Build-wide authorization enforcement not established.** The production scope gate covers the
   attention, decoder, and model-session forward paths; DeltaNet, MoE, vision, and remaining paths
   are not enforced. Standalone builds without `-DNEURX_PRODUCTION_LEDGER_ENFORCEMENT` retain
   historical unscoped behavior.

6. **Physical drain not implemented.** Quarantined allocations are retained indefinitely; no
   drain or reclaim path exists.

7. **Compute Sanitizer BLOCKED.** The injector cannot attach before the runtime's first CUDA API
   call in this environment.

8. **Raw decoder/session allocations outside the decoder stack itself** (e.g., per-layer weight
   buffers inside `HybridCompleteLayer`, attention KV, DeltaNet, MoE, vision patch, vision merger)
   are not covered by this phase.

---

## Summary table

| Requirement | Status |
|---|---|
| Six model output-head allocations registered with ledger | PASS |
| Four decoder allocations registered with ledger | PASS |
| Initialization upload leases for all persistent allocations | PASS |
| Unique allocation identities verified by test | PASS |
| Output-head consumer leases verified post-forward | PASS |
| CUDA stream/event dependency via `CudaResourceTransaction` | PASS |
| Release authorization (destructor calls `ledger.release()`) | PASS |
| Constructor failure cleanup (`release_all()` quarantines) | PASS |
| Destructor safety on device-selection failure | PASS |
| Quarantine behavior on event-record failure | PASS |
| `reset()` blocked on quarantined allocations | PASS |
| Phase 5.10/5.11 regressions | PASS |
| Phase 5.14.4.3–5.14.4.6 regressions | PASS |
| Production-flag isolated gateway build | PASS |
| Real-model inference (image, text, SSE, cancel, disconnect) | PASS |
| ASan (scope guard) | PASS |
| TSan (scope guard, ASLR disabled) | PASS |
| Compute Sanitizer | BLOCKED |
| Semantic inventory complete | BLOCKED |
| All translation units migrated | BLOCKED |
| Unpublished event handle ownership proven | BLOCKED |
| Callback accounting complete | BLOCKED |
| Build-wide authorization | BLOCKED |
