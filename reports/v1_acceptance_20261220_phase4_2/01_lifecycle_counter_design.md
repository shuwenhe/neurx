# Phase 4.2 — Per-Request Lifecycle Accounting Design

## Overview
Per-request lifecycle instrumentation to establish exactly-once invariants for terminal transitions, worker release, and request-owned resource release.

## Lifecycle Counter Structure

Each request is tracked with a diagnostic record keyed by `request_id` and `owner_id`:

```c++
struct RequestLifecycleRecord {
  std::string request_id;
  std::string owner_id;
  
  // Terminal state: exactly 1
  std::atomic<uint64_t> terminal_transition_count{0};
  
  // Registry: exactly 1 for registered requests
  std::atomic<uint64_t> registry_unregister_count{0};
  
  // Worker: exactly 1 acquire and 1 release (or 0 of each if cancelled before acquire)
  std::atomic<uint64_t> worker_acquire_count{0};
  std::atomic<uint64_t> worker_release_count{0};
  
  // CUDA: exactly 1 allocation and 1 release per owned resource
  // Track by resource ID to prevent double-counting
  std::set<std::string> cuda_allocated;    // resource IDs
  std::set<std::string> cuda_released;     // resource IDs
  
  // KV-cache: distinguish session-owned from request-owned
  std::atomic<uint64_t> kv_allocation_count{0};  // request-owned only
  std::atomic<uint64_t> kv_release_count{0};     // request-owned only
  
  // Cleanup: exactly 1
  std::atomic<uint64_t> cleanup_completion_count{0};
  
  // Final terminal state
  std::string final_terminal_state;  // "complete", "cancelled", "error", "unknown"
};
```

## Exactly-Once Invariants

For each tested request:

### 1. Terminal State
```
terminal_transition_count == 1
```
Marked when request reaches terminal state (success, error, or cancellation).

### 2. Registry
```
registry_unregister_count == 1  (for requests that entered registry)
registry_unregister_count == 0  (for requests rejected at registration)
```

### 3. Worker
For normal requests:
```
worker_acquire_count == 1
worker_release_count == 1
```

For requests cancelled before worker acquisition:
```
worker_acquire_count == 0
worker_release_count == 0
```

### 4. CUDA
For every request-owned CUDA allocation:
```
cuda_allocated[resource_id] appears exactly once
cuda_released[resource_id] appears exactly once
No cuda_released[id] without matching cuda_allocated[id]
No duplicate cuda_allocated[id] for same request
No duplicate cuda_released[id] for same request
```

### 5. KV-Cache
Distinguish:
- **Session-owned**: reusable buffers, retained across requests, freed at shutdown
- **Request-owned**: logical cache state, freed after request completion

```
kv_allocation_count + kv_release_count == 2 OR both == 0
(one allocation, one release per request-owned KV state)
```

A logical cache reset does NOT count as physical release. Physical release occurs only when:
- Request cleanup completes
- Buffers are deallocated
- No use-after-free is possible

### 6. Cleanup
```
cleanup_completion_count == 1
```
Marked only after:
- All required request-owned resources have reached documented final state
- Worker is released
- Registry is unregistered
- Terminal state is marked

## Instrumentation Points

### Production Gateway
No changes to production gateway.

### Diagnostic Gateway
Add minimal instrumentation to openai_gateway.cpp:

1. **Global Registry** (thread-safe):
```c++
std::mutex g_lifecycle_records_mutex;
std::map<std::pair<std::string, std::string>, RequestLifecycleRecord> g_lifecycle_records;
```

2. **Registration Hooks**:
   - `register_request()`: Create lifecycle record
   - `unregister_request()`: Increment `registry_unregister_count`, mark cleanup complete

3. **Worker Lifecycle**:
   - `acquire()` succeeds: Increment `worker_acquire_count`
   - `release()`: Increment `worker_release_count`

4. **Terminal Transition**:
   - `complete_request()`: Increment `terminal_transition_count`
   - `finish_cancel()`: Increment `terminal_transition_count`, record `final_terminal_state`

5. **CUDA Tracking**:
   - Hook allocation sites with resource identity
   - Hook release sites with resource identity
   - Track in `cuda_allocated` / `cuda_released` sets

6. **KV-Cache Tracking**:
   - Request-owned allocation: Increment `kv_allocation_count`
   - Request-owned release: Increment `kv_release_count`

## Diagnostic Metrics Endpoint

New diagnostic metrics via `/metrics`:

```
neurx_lifecycle_terminal_transition_count{request_id,owner_id,final_state}
neurx_lifecycle_registry_unregister_count{request_id,owner_id}
neurx_lifecycle_worker_acquire_count{request_id,owner_id}
neurx_lifecycle_worker_release_count{request_id,owner_id}
neurx_lifecycle_cuda_allocations{request_id,owner_id}
neurx_lifecycle_cuda_releases{request_id,owner_id}
neurx_lifecycle_kv_allocations{request_id,owner_id}
neurx_lifecycle_kv_releases{request_id,owner_id}
neurx_lifecycle_cleanup_count{request_id,owner_id}
```

For safety (no API key/auth token leakage):
- Do NOT include full `request_id` if it contains secrets
- Use sanitized internal identifier only
- Do NOT expose `owner_id` if it relates to customer identity
- Provide counts only, never customer data

## Test Strategy

### Controlled HTTP Race (100 iterations)

1. Register request
2. Acquire worker (at barrier: `worker_acquired`)
3. Reach terminal barrier
4. Submit cancellation (HTTP POST `/v1/requests/{id}/cancel`)
5. Release barrier
6. Collect HTTP responses
7. Query lifecycle counters via `/metrics`
8. Verify invariants:
   - `terminal_transition_count == 1`
   - `registry_unregister_count == 1`
   - `worker_acquire_count == 1`
   - `worker_release_count == 1`
   - Final registry and active counts == 0
   - `cleanup_completion_count == 1`

### Additional Scenarios

1. **Normal completion**: No cancellation, verify success path lifecycle
2. **Queued cancellation**: Cancel before worker acquisition, verify zero worker acquire/release
3. **Active cancellation**: Cancel during inference, verify worker is released
4. **Repeated cancellation**: Cancel same request twice, verify second cancel returns 404
5. **Client disconnect**: Close connection during inference, verify cleanup
6. **Shutdown during active**: Graceful shutdown with active request, verify cleanup

### Negative Controls

Isolated unit test fixtures (do NOT inject into production):

1. **Duplicate terminal transition**: Call `complete_request()` twice, verify diagnostic fires
2. **Duplicate registry unregistration**: Call `unregister_request()` twice, verify diagnostic fires
3. **Duplicate worker release**: Call `release()` twice, verify diagnostic fires
4. **Duplicate CUDA release**: Add same resource to `cuda_released` twice, verify diagnostic fires
5. **Missing CUDA release**: Allocate resource but do not release, verify diagnostic assertion

## Success Criteria

### Positive Tests (100+ iterations each)
✓ Terminal cancellation: 100/100 iterations pass invariants
✓ Normal completion: All requests reach `cleanup_completion_count == 1`
✓ Queued cancellation: `worker_acquire_count == 0` for cancelled before worker
✓ Active cancellation: Worker acquired, then released, then cleanup complete
✓ Disconnect: Cleanup marked as complete despite client disconnect
✓ Shutdown: All active requests complete cleanup before server exit

### Negative Controls
✓ Duplicate terminal transition detected and fails assertion
✓ Duplicate registry unregistration detected and fails assertion
✓ Duplicate worker release detected and fails assertion
✓ Duplicate CUDA release detected and fails assertion
✓ Missing CUDA release detected and fails assertion

## Evidence Preservation

All test evidence saved to `/app/shuwen/neurx/reports/v1_acceptance_20261220_phase4_2/`:

- `00_environment.json`: Build info, model, test configuration
- `01_lifecycle_counter_design.md`: This design document
- `02_terminal_cancel_100.json`: 100 terminal cancellation iterations
- `03_normal_completion.json`: Normal completion test results
- `04_queued_cancellation.json`: Queued cancellation test results
- `05_active_cancellation.json`: Active cancellation test results
- `06_disconnect.json`: Client disconnect test results
- `07_shutdown.json`: Graceful shutdown test results
- `08_negative_controls.json`: Negative control test results
- `09_resource_accounting.json`: Final resource accounting summary
- `FINAL_PHASE4_2_REPORT.md`: Executive summary

Each test iteration stored independently (not aggregated).

## Non-Goals

- Do NOT modify production gateway
- Do NOT weaken assertions
- Do NOT suppress errors
- Do NOT claim zero leaks from registry counters alone
- Do NOT count logical KV reset as physical release
- Do NOT terminate unrelated processes
- Do NOT commit or push automatically
