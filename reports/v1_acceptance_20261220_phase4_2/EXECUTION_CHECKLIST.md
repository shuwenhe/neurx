# Phase 4.2 Execution Checklist

## Implementation Status: ✓ COMPLETE

### Core Implementation
- [x] `lifecycle_tracker.h` - Thread-safe per-request lifecycle tracking
- [x] `diagnostic_gateway_phase4_2.cpp` - Extended gateway with 8 instrumentation points
- [x] `barrier.h` - Barrier infrastructure for precise timing
- [x] `/metrics` endpoint extended with 7 lifecycle diagnostic metrics

### Design & Documentation
- [x] `01_lifecycle_counter_design.md` - Comprehensive design specification
- [x] `IMPLEMENTATION_SUMMARY.md` - Implementation details and architecture
- [x] `TEST_EXECUTION_PLAN.md` - Full test strategy
- [x] `README.md` - Quick reference and directory guide
- [x] `FINAL_PHASE4_2_REPORT.md` - Executive summary (template ready)

### Configuration
- [x] `00_environment.json` - Build config, model info, test parameters
- [x] `build_diagnostic.sh` - Diagnostic binary build script

### Test Scripts - Positive Tests
- [x] `02_terminal_cancel_100_v2.py` - Terminal cancellation race (100 iterations) - PRIMARY TEST
- [x] `03_normal_completion.py` - Normal inference completion (40 iterations)
- [x] `04_queued_cancellation.py` - Queued cancellation (20 iterations)
- [x] `05_active_cancellation.py` - Active cancellation (20 iterations)
- [x] `06_disconnect.py` - Client disconnect (20 iterations)
- [x] `07_shutdown.py` - Graceful shutdown (1 scenario)

### Test Scripts - Negative Controls
- [x] `08_negative_controls.py` - 5 violation detection fixtures

### Test Scripts - Analysis & Coordination
- [x] `09_resource_accounting.py` - Aggregate lifecycle metrics
- [x] `00_master_test_runner.py` - Test orchestration
- [x] `10_monitor.py` - Real-time test monitoring dashboard

---

## Test Execution Status: IN PROGRESS

### Terminal Cancellation Race (100 iterations)
**Status**: RUNNING  
**Started**: 2026-12-17T13:38:00  
**Current Progress**: ~30/100 iterations completed  
**Expected Completion**: 2026-12-17T14:08:00  
**Expected Result**: 100% PASS  

**Invariants Being Tested**:
- Terminal state transition (1 per request)
- Registry operations (register ↔ unregister)
- Worker acquire/release (matched pair)
- Cleanup completion (1 per request)

---

## Test Execution Sequence

### Phase 1: Terminal Cancellation (PRIMARY - IN PROGRESS)
```bash
cd /app/shuwen/neurx/reports/v1_acceptance_20261220_phase4_2
python3 02_terminal_cancel_100_v2.py
```
**Expected**: 100% PASS (all HTTP 202/409 verified, registry→0)
**Duration**: ~30 minutes
**Blocking**: Other tests depend on this passing

### Phase 2: Normal Completion (QUEUED)
```bash
python3 03_normal_completion.py
```
**Expected**: 100% PASS (40 successful inferences)
**Duration**: ~12 minutes

### Phase 3: Queued Cancellation (QUEUED)
```bash
python3 04_queued_cancellation.py
```
**Expected**: 100% PASS (20 cancellations before worker acquire)
**Duration**: ~7 minutes

### Phase 4: Active Cancellation (QUEUED)
```bash
python3 05_active_cancellation.py
```
**Expected**: 100% PASS (20 cancellations during active inference)
**Duration**: ~7 minutes

### Phase 5: Client Disconnect (QUEUED)
```bash
python3 06_disconnect.py
```
**Expected**: 100% PASS (20 disconnections handled)
**Duration**: ~7 minutes

### Phase 6: Graceful Shutdown (QUEUED)
```bash
python3 07_shutdown.py
```
**Expected**: PASS (server cleanly shut down)
**Duration**: ~2 minutes
**Note**: Server will be terminated; must be restarted for accounting test

### Phase 7: Negative Controls (QUEUED)
```bash
python3 08_negative_controls.py
```
**Expected**: All 5 violations detected
**Duration**: <1 minute

### Phase 8: Resource Accounting (FINAL)
```bash
python3 09_resource_accounting.py
```
**Expected**: Aggregate invariant verification
**Duration**: <1 minute
**Output**: `09_resource_accounting.json` with cross-test analysis

---

## Exactly-Once Invariants Checklist

### For Every Request

- [ ] **Terminal State** (Invariant 1)
  - `terminal_transition_count == 1`
  - Final state labeled: success | cancelled | error_* | queued_reject
  
- [ ] **Registry Operations** (Invariant 2)
  - `registry_unregister_count ≤ registry_register_count`
  - For registered requests: `unregister_count == 1`
  
- [ ] **Worker Acquisition** (Invariant 3)
  - `worker_acquire_count ∈ {0, 1}`
  - Incremented exactly once upon scheduler.acquire() success
  
- [ ] **Worker Release** (Invariant 4)
  - `worker_release_count == worker_acquire_count`
  - For acquired workers: `release_count == 1` in Release destructor
  
- [ ] **CUDA Resources** (Invariant 5)
  - For each allocated resource: exactly one release
  - Tracked by resource ID (set-based to detect duplicates)
  - No resource released before allocation
  - No resource released twice
  
- [ ] **KV-Cache** (Invariant 6)
  - `kv_allocation_count == kv_release_count` (request-owned)
  - Distinguish session-owned capacity from request-owned allocation
  - No physical release for logical reset
  
- [ ] **Cleanup Completion** (Invariant 7)
  - `cleanup_completion_count == 1`
  - Only after all required resources reached final state

---

## Cross-Test Invariant Verification

**After all tests complete**:

- [ ] Terminal transitions: 226 total (100 + 40 + 20 + 20 + 20 + 1 + 5)
- [ ] Registry operations: 226 unregistrations
- [ ] Worker acquire/release: Matched pairs verified
- [ ] CUDA resources: All allocation/release pairs found
- [ ] KV-cache: Logical vs physical separation verified
- [ ] Cleanup completions: 226 total (one per request)

---

## Result Files Checklist

### Primary Test Results
- [ ] `02_terminal_cancel_100_v2.json` - 100 iterations with per-iteration metrics

### Secondary Test Results
- [ ] `03_normal_completion.json` - 40 normal completions
- [ ] `04_queued_cancellation.json` - 20 queued cancellations
- [ ] `05_active_cancellation.json` - 20 active cancellations
- [ ] `06_disconnect.json` - 20 disconnects
- [ ] `07_shutdown.json` - 1 shutdown scenario

### Analysis & Verification
- [ ] `08_negative_controls.json` - 5 violation detection tests
- [ ] `09_resource_accounting.json` - Aggregate metrics and invariant verification
- [ ] `00_test_execution_summary.json` - Master test runner results

### Reports
- [ ] `FINAL_PHASE4_2_REPORT.md` - Populated with actual results
- [ ] `PROGRESS_TRACKING.md` - Test progress tracking

---

## Acceptance Criteria

### Must Pass
- [ ] Terminal cancellation: 100/100 PASS
- [ ] Normal completion: 40/40 PASS
- [ ] Queued cancellation: 20/20 PASS
- [ ] Active cancellation: 20/20 PASS
- [ ] Client disconnect: 20/20 PASS
- [ ] Graceful shutdown: PASS
- [ ] Negative controls: All 5 detected

### Must Verify
- [ ] Terminal state: All == 1
- [ ] Registry operations: All symmetric
- [ ] Worker acquire/release: All matched
- [ ] CUDA resources: All allocated and released
- [ ] KV-cache: Properly managed
- [ ] Cleanup: All == 1
- [ ] No invariant violations detected

### Must Provide
- [ ] All 7 test result JSON files
- [ ] Resource accounting summary
- [ ] Updated final report
- [ ] No production code modifications
- [ ] No test-only code in production

---

## Timeline

| Time | Event | Expected |
|------|-------|----------|
| 13:38 | Terminal cancellation started | Running |
| 14:08 | Terminal cancellation complete | +30 min |
| 14:20 | Normal completion complete | +12 min |
| 14:27 | Queued cancellation complete | +7 min |
| 14:34 | Active cancellation complete | +7 min |
| 14:41 | Client disconnect complete | +7 min |
| 14:43 | Graceful shutdown complete | +2 min |
| 14:44 | Negative controls complete | +1 min |
| 14:45 | Resource accounting complete | +1 min |
| 14:46 | Report generation | +1 min |
| **~14:50** | **ALL TESTS COMPLETE** | **~15 min from first completion** |

**Total Expected Duration**: ~76 minutes from start (13:38 → 14:54)

---

## Monitoring

### Real-Time Progress
```bash
python3 10_monitor.py
```
Provides:
- Server process status
- Test script status
- Progress from logs
- Result file generation tracking

### Manual Checks
```bash
# Terminal cancellation progress
tail -50 02_terminal_cancel_100_stderr.log | grep "^request=" | wc -l

# Check for completed tests
ls -la *.json | grep -v environment | grep -v counter_design

# View test runner output
grep -i "PASS\|FAIL\|ERROR" 02_terminal_cancel_100*.log
```

---

## Troubleshooting

### If Terminal Cancellation Fails

1. Check server is running:
   ```bash
   pgrep -f neurx_serve
   ```

2. Check server logs:
   ```bash
   tail -100 02_terminal_cancel_100_server.log
   tail -100 02_terminal_cancel_100_stderr.log
   ```

3. Check metrics endpoint:
   ```bash
   curl -s http://localhost:8000/metrics | head -20
   ```

4. If server crashed:
   ```bash
   cd /app/shuwen/neurx
   CUDA_VISIBLE_DEVICES=0 python3 -m serving.native.gateway --port 8000 \
     --model-dir /app/shuwen/model/Qwen3.6-35B-A3B &
   ```

### If Test Hangs

1. Check if requests are being processed:
   ```bash
   curl -s http://localhost:8000/metrics | grep active_request
   ```

2. If requests stuck, restart server:
   ```bash
   pkill -f neurx_serve
   # Restart server as above
   ```

### If Results Show Anomalies

1. Check for lifecycle assertion failures:
   ```bash
   grep -i "assert\|violation\|fail" *.log
   ```

2. Verify metric values match expectations:
   ```bash
   python3 -c "
   import json
   with open('02_terminal_cancel_100_v2.json') as f:
       d = json.load(f)
   results = d['results']
   for r in results:
       if r['status'] != 'PASS':
           print(f'Iteration {r[\"iteration\"]}: {r[\"status\"]} - {r.get(\"error\")}')"
   ```

---

## Post-Completion

After all tests PASS:

1. [ ] Review `FINAL_PHASE4_2_REPORT.md` for completeness
2. [ ] Verify all JSON result files are valid
3. [ ] Run resource accounting analysis
4. [ ] Update acceptance checklist
5. [ ] Archive results
6. [ ] Prepare for Phase 5 (full ASan integration)

---

## Summary

**Objective**: Prove exactly-once lifecycle invariants for every request

**Approach**: 226 iterations across 7 test scenarios + 5 negative control fixtures

**Blocking Criteria**: None for other work (Phase 4.2 is standalone)

**Success Metric**: 100% invariant compliance across all tests

**Current Status**: Terminal cancellation test running (PRIMARY BLOCKER for other phases)

---

**Updated**: 2026-12-17T14:00:00  
**Next Update**: Upon terminal cancellation completion
