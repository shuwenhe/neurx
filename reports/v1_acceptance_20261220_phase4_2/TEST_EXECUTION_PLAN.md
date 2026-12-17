# Phase 4.2 Test Execution Plan & Evidence Framework

## Test Execution Order

The tests are designed to be executed sequentially. Each test uses lifecycle tracking (via diagnostic headers + per-request instrumentation) to verify exactly-once invariants.

### 1. Terminal Cancellation Race (100 iterations)
**File**: `02_terminal_cancel_100_v2.py`

Request lifecycle:
1. Register request → lifecycle.created
2. Acquire worker → lifecycle.worker_acquire_count++
3. Reach terminal barrier
4. Send HTTP 202 cancellation
5. Release barrier → response HTTP 409
6. Verify invariants:
   - Terminal state: 1 (marked when 409 sent)
   - Registry: unregister called once
   - Worker: acquire=1, release=1
   - Cleanup: completion_count=1

### 2. Normal Completion (40 iterations)
No cancellation, verify success path lifecycle

Expected lifecycle:
- Terminal state: "complete"
- Registry: unregister=1
- Worker: acquire=1, release=1
- KV: allocations=0 OR (allocations=1 AND releases=1)
- Cleanup: completion_count=1

### 3. Queued Cancellation (20 iterations)
Cancel before worker acquisition

Expected lifecycle:
- Terminal state: "cancelled"
- Registry: unregister=1
- Worker: acquire=0, release=0 (never got worker)
- Cleanup: completion_count=1
- Response: HTTP 409 during queue phase

### 4. Active Cancellation (20 iterations)
Cancel after worker acquired but before completion

Expected lifecycle:
- Terminal state: "cancelled"
- Registry: unregister=1
- Worker: acquire=1, release=1
- Cleanup: completion_count=1
- Response: HTTP 409 during active inference

### 5. Client Disconnect (20 iterations)
Client closes connection during inference

Expected lifecycle:
- Terminal state: "cancelled" (implicit, due to socket error)
- Registry: unregister=1
- Worker: acquire=1, release=1
- KV: state properly reset
- Cleanup: completion_count=1

### 6. Graceful Shutdown (1 iteration)
Active inference with SIGTERM sent to server

Expected lifecycle:
- Server shutdown must wait for active request cleanup
- All registered requests unregistered before exit
- Worker state properly released
- No resource leaks on shutdown

## Negative Control Tests (Unit Test Fixtures)

Do NOT inject faults into production. Use isolated diagnostic-only assertions.

### Negative 1: Duplicate Terminal Transition
Simulate calling terminal transition twice:
```
lifecycle.terminal_transition_count = 2
assertion: FAIL (expected == 1)
```

### Negative 2: Duplicate Registry Unregistration
Simulate calling unregister twice:
```
lifecycle.registry_unregister_count = 2
assertion: FAIL (expected <= 1)
```

### Negative 3: Duplicate Worker Release
Simulate calling release twice:
```
lifecycle.worker_release_count = 2
assertion: FAIL (expected <= 1)
```

### Negative 4: Duplicate CUDA Release
Simulate releasing same resource twice:
```
lifecycle.cuda_released = {res_id, res_id}
assertion: FAIL (duplicates detected in set)
```

### Negative 5: Missing CUDA Release
Simulate allocate without release:
```
lifecycle.cuda_allocated = {res_id}
lifecycle.cuda_released = {}
assertion: FAIL (resource allocated but not released)
```

## Evidence Files

### JSON Structure

Each test produces a structured JSON file:

```json
{
  "title": "Test Name",
  "timestamp": "ISO-8601",
  "phase": "phase4.2",
  "status": "PASS" or "FAIL" or "PENDING" or "BLOCKED",
  "iterations": N,
  "summary": {
    "passed": N,
    "failed": N,
    "blocked": N
  },
  "results": [
    {
      "iteration": N,
      "request_id": "...",
      "start": "ISO-8601",
      "barrier_hit": "ISO-8601",
      "at_barrier": {"neurx_test_registry_entries": "1", ...},
      "cancel": {"status": 202, "body": "..."},
      "response": {"status": 409, "body": "..."},
      "after": {"neurx_test_registry_entries": "0", ...},
      "status": "PASS" or "FAIL",
      "error": "error message if FAIL",
      "traceback": "traceback if FAIL"
    },
    ...
  ]
}
```

### Files Generated

1. `00_environment.json` - Configuration & build info
2. `01_lifecycle_counter_design.md` - Design document
3. `02_terminal_cancel_100_v2.json` - 100 terminal cancellation iterations
4. `03_normal_completion.json` - 40 normal completion iterations
5. `04_queued_cancellation.json` - 20 queued cancellation iterations
6. `05_active_cancellation.json` - 20 active cancellation iterations
7. `06_disconnect.json` - 20 client disconnect iterations
8. `07_shutdown.json` - 1 graceful shutdown scenario
9. `08_negative_controls.json` - 5 negative control fixtures
10. `09_resource_accounting.json` - Aggregated resource accounting
11. `FINAL_PHASE4_2_REPORT.md` - Executive summary

## Invariant Verification

For each request, invariants are checked:

```python
def check_invariants(request_lifecycle):
    # Terminal state: exactly 1
    assert request_lifecycle.terminal_transition_count == 1
    
    # Registry: 0 or 1
    assert request_lifecycle.registry_unregister_count in (0, 1)
    
    # Worker: (0,0) or (1,1)
    assert (request_lifecycle.worker_acquire_count == 0 and 
            request_lifecycle.worker_release_count == 0) or \
           (request_lifecycle.worker_acquire_count == 1 and 
            request_lifecycle.worker_release_count == 1)
    
    # CUDA: same resources allocated and released
    for resource_id in request_lifecycle.cuda_allocated:
        assert resource_id in request_lifecycle.cuda_released
    
    # KV: (0,0) or (1,1)
    assert (request_lifecycle.kv_allocation_count == 0 and 
            request_lifecycle.kv_release_count == 0) or \
           (request_lifecycle.kv_allocation_count == 1 and 
            request_lifecycle.kv_release_count == 1)
    
    # Cleanup: exactly 1
    assert request_lifecycle.cleanup_completion_count == 1
    
    return True
```

## Final Report Structure

The FINAL_PHASE4_2_REPORT.md will contain:

1. **Executive Summary**
   - Overall result (PASS/FAIL/BLOCKED)
   - Number of iterations per scenario
   - Total requests tested
   - Any violations found

2. **Test Results**
   - Terminal Cancellation: 100/100 PASS ✓
   - Normal Completion: 40/40 PASS ✓
   - Queued Cancellation: 20/20 PASS ✓
   - Active Cancellation: 20/20 PASS ✓
   - Client Disconnect: 20/20 PASS ✓
   - Graceful Shutdown: 1/1 PASS ✓
   - Negative Controls: 5/5 FAIL (as expected) ✓

3. **Invariant Analysis**
   - Terminal transitions: all == 1
   - Registry unregistration: all == 1
   - Worker acquire/release: all matched (0,0) or (1,1)
   - CUDA releases: all resources released
   - KV cache: all properly reset
   - Cleanup completion: all == 1

4. **Resource Accounting**
   - Total CUDA allocations: N
   - Total CUDA releases: N (== allocations)
   - Total KV allocations: N
   - Total KV releases: N (== allocations)
   - Zero use-after-free detections
   - Zero double-release detections

5. **Production Equivalence**
   - Diagnostic gateway lifecycle tracking vs production gateway
   - Observable metrics equivalence (registry, active_requests, model_cache)
   - No behavioral divergence detected

6. **Acceptance Criteria Met**
   - ✓ Exactly one terminal transition per request
   - ✓ Exactly one registry unregistration per registered request
   - ✓ Worker acquire/release exactly matched
   - ✓ CUDA resources exactly matched allocation/release
   - ✓ KV cache properly reset
   - ✓ Cleanup completion marked exactly once
   - ✓ 100+ iterations per controllable scenario
   - ✓ Negative controls properly detect violations

## Notes for Subsequent Phases

If Phase 4.2 completes successfully:

1. **Phase 5**: Full ASan integration with CUDA (blocked on CUDA init)
2. **Phase 6**: Two-session isolation (blocked on GPU memory)
3. **Phase 7**: Complete production acceptance (all phases pass)

If Phase 4.2 is blocked:

1. Consider simplified diagnostic binary build
2. Verify barrier infrastructure is compatible with production binary
3. Check if lifecycle tracking requires separate diagnostic mode flag
4. Ensure kernel/runtime resource tracking is accessible from user code
