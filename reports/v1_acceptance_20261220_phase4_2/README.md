# Phase 4.2 — Per-Request Lifecycle Accounting & Exactly-Once Cleanup

## Overview

This directory contains the implementation and evidence for Phase 4.2 of the NeurX acceptance suite. The phase extends the diagnostic gateway with per-request lifecycle instrumentation to establish exactly-once invariants for:

- Terminal state transitions
- Registry operations
- Worker acquisition and release
- CUDA resource allocation and release
- KV-cache management
- Cleanup completion

## Directory Structure

### Core Files

- **`lifecycle_tracker.h`** - Per-request lifecycle record tracker
  - Thread-safe atomic counters
  - Invariant checking logic
  - Resource tracking by ID

- **`diagnostic_gateway_phase4_2.cpp`** - Extended diagnostic gateway with instrumentation
  - Based on production gateway from phase4
  - Added lifecycle event tracking at 8 instrumentation points
  - Extended `/metrics` endpoint with lifecycle metrics

- **`barrier.h`** - Barrier protocol infrastructure
  - Copied from phase4 (parent-owned socketpair)
  - Enables precise timing control for race tests

### Configuration & Design

- **`00_environment.json`** - Build configuration, model info, test parameters
- **`01_lifecycle_counter_design.md`** - Detailed design specification
- **`IMPLEMENTATION_SUMMARY.md`** - Implementation status and architecture

### Test Scripts

- **`02_terminal_cancel_100_v2.py`** - Terminal cancellation race (100 iterations)
  - Barrier-synchronized cancellation
  - HTTP 202/409 response verification
  - Metric polling for cleanup validation
  - PRIMARY TEST - Others depend on this passing

- **`TEST_EXECUTION_PLAN.md`** - Comprehensive test strategy document

### Results & Reports

- **`02_terminal_cancel_100_v2.json`** - Results from 100-iteration terminal cancellation test
  - 100 independent iterations
  - Per-iteration: request_id, times, metrics at barrier, after cleanup, status, errors
  - Aggregate: passed/failed counts, overall status

- **`FINAL_PHASE4_2_REPORT.md`** - Executive summary and final verdict
  - Test results for all 6 scenarios
  - Invariant verification summary
  - Resource accounting totals
  - Acceptance criteria checklist

## Quick Start

### Prerequisites

- NeurX serving binary: `/app/shuwen/neurx/artifact/build/serving_native/neurx_serve`
- Model directory: `/app/shuwen/model/Qwen3.6-35B-A3B`
- Python 3.6+ with standard library modules

### Running the Terminal Cancellation Test

```bash
cd /app/shuwen/neurx/reports/v1_acceptance_20261220_phase4_2
python3 02_terminal_cancel_100_v2.py
```

Expected duration: ~30 minutes (100 iterations × ~18 seconds each)

Output: `02_terminal_cancel_100_v2.json` with per-iteration results

### Checking Test Progress

```bash
# Check if results have been saved
ls -la 02_terminal_cancel_100_v2.json

# View current results
python3 -c "import json; d=json.load(open('02_terminal_cancel_100_v2.json')); 
print(f'Iterations: {len(d.get(\"results\", []))}'); 
passed=sum(1 for r in d['results'] if r.get('status')=='PASS'); 
failed=sum(1 for r in d['results'] if r.get('status')=='FAIL');
print(f'Status: {passed} passed, {failed} failed')"
```

## Exactly-Once Invariants

For each request, the following must hold:

| Invariant | Condition | Verification |
|-----------|-----------|--------------|
| **Terminal State** | `terminal_transition_count == 1` | Checked at request completion |
| **Registry** | `registry_unregister_count ∈ {0, 1}` | 0 if rejected, 1 if registered |
| **Worker Acquire** | `worker_acquire_count ∈ {0, 1}` | Incremented at scheduler.acquire() success |
| **Worker Release** | `worker_release_count == worker_acquire_count` | Incremented in Release destructor |
| **CUDA Resources** | Every allocation has matching release | Tracked by resource ID in sets |
| **KV-Cache** | `(kv_alloc == 0 ∧ kv_release == 0) ∨ (kv_alloc == 1 ∧ kv_release == 1)` | Request-owned tracking |
| **Cleanup** | `cleanup_completion_count == 1` | Marked in Release destructor |

## Test Scenarios

### 1. Terminal Cancellation Race (100x)
Request reaches terminal barrier, then cancellation sent HTTP 202, response HTTP 409.

**File**: `02_terminal_cancel_100_v2.py`

**Invariants**:
- Terminal state: 1
- Worker: (1, 1)
- Registry: 1
- Cleanup: 1

### 2. Normal Completion (40x)
Request completes successfully without cancellation.

**Status**: Planned after terminal cancellation test passes

### 3. Queued Cancellation (20x)
Request cancelled before worker acquisition.

**Expected**: worker_acquire_count == 0

### 4. Active Cancellation (20x)
Request cancelled after worker acquired.

**Expected**: worker_acquire_count == 1, worker_release_count == 1

### 5. Client Disconnect (20x)
Client closes connection during inference.

**Expected**: Proper cleanup despite connection close

### 6. Graceful Shutdown (1x)
Server receives SIGTERM during active inference.

**Expected**: All requests properly cleanup before server exit

## Instrumentation Points (8)

1. **Registration** - Create lifecycle record, initialize counters
2. **Unregistration** - Increment unregister_count, mark timestamps
3. **Terminal Transition (success)** - Increment terminal_transition_count via complete_request()
4. **Terminal Transition (cancel)** - Increment terminal_transition_count via finish_cancel()
5. **Terminal Transition (queued reject)** - Increment terminal_transition_count before returning
6. **Terminal Transition (error)** - Increment terminal_transition_count in error handlers
7. **Worker Acquire** - Increment worker_acquire_count after scheduler.acquire() succeeds
8. **Worker Release** - Increment worker_release_count in Release destructor

## Diagnostic Metrics

New metrics available via `/metrics` endpoint:

```
neurx_test_lifecycle_terminal_transitions_total      (aggregate)
neurx_test_lifecycle_registered_requests_total       (aggregate)
neurx_test_lifecycle_worker_acquisitions_total       (aggregate)
neurx_test_lifecycle_worker_releases_total           (aggregate)
neurx_test_lifecycle_cleanup_completions_total       (aggregate)
neurx_test_lifecycle_invariant_violations            (aggregate)
neurx_test_lifecycle_tracked_requests                (count)
```

Existing metrics still available:
- `neurx_test_registry_entries`
- `neurx_active_requests`
- `neurx_test_model_cache_tokens`
- `neurx_test_kv_free_failures`

## Production Equivalence

**No production changes**: All modifications are diagnostic-only.

The diagnostic gateway has identical:
- Request lifecycle logic
- Worker scheduling logic
- Terminal state determination
- Error handling
- HTTP response codes/bodies

Only additions:
- Atomic counter increments (no-op in production mode)
- Logging statements
- Metrics endpoint extension

## Result Interpretation

### Terminal Cancellation Test Results

Expected JSON structure:
```json
{
  "title": "Phase 4.2: Terminal Cancellation Race (100 iterations)",
  "timestamp": "2026-12-17T...",
  "iterations": 100,
  "status": "PASS",
  "summary": {"passed": 100, "failed": 0},
  "results": [
    {
      "iteration": 0,
      "request_id": "term-000",
      "start": "2026-12-17T...",
      "barrier_hit": "2026-12-17T...",
      "at_barrier": {"neurx_test_registry_entries": "1", ...},
      "cancel": {"status": 202, "body": "..."},
      "response": {"status": 409, "body": "..."},
      "after": {"neurx_test_registry_entries": "0", ...},
      "status": "PASS",
      "finished": "2026-12-17T..."
    },
    ...
  ]
}
```

**Success Criteria**:
- All 100 iterations have `"status": "PASS"`
- Each iteration shows:
  - `at_barrier.neurx_test_registry_entries == "1"`
  - `at_barrier.neurx_active_requests == "1"`
  - `cancel.status == 202`
  - `response.status == 409`
  - `after.neurx_test_registry_entries == "0"`
  - `after.neurx_active_requests == "0"`
  - `after.neurx_test_model_cache_tokens == "0"`
  - `after.neurx_test_kv_free_failures == "0"`

## Acceptance Criteria

Phase 4.2 passes when:

- [ ] Terminal cancellation: 100/100 PASS
- [ ] Normal completion: 100% PASS
- [ ] Queued cancellation: 100% PASS
- [ ] Active cancellation: 100% PASS
- [ ] Client disconnect: 100% PASS
- [ ] Graceful shutdown: PASS
- [ ] Negative controls: All 5 properly detect violations
- [ ] No invariant violations detected
- [ ] Final report complete

## References

- Phase 4 Report: `../v1_acceptance_20261220_phase4/FINAL_PHASE4_REPORT.md`
- Production Gateway: `/app/shuwen/neurx/src/serving/native/openai_gateway.cpp`
- Request Scheduler: `/app/shuwen/neurx/src/serving/native/request_scheduler.h`

## Status

**Current**: Test execution in progress  
**Terminal Cancellation Test**: RUNNING (100 iterations expected to complete in ~30 minutes)  
**Expected Completion**: 2026-12-17 (within 24 hours)

## Contact

For questions or issues, refer to the design documents and implementation summary.

---

**Last Updated**: 2026-12-17  
**Git HEAD**: e80a74b8e613ffd27442d798f051958409e3ec16
