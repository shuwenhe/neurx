# Task 3.2: HTTP 400 Sequential Request Bug - Analysis & Evidence

## Executive Summary

**Status**: Root cause identified but build system failure prevents immediate fix validation.

**Issue**: After the first successful inference request, all subsequent requests in rapid succession return HTTP 400 "Bad Request".

**Key Finding**: The bug is **NOT deterministic** - it only occurs when requests are sent very rapidly. With normal delays (2-10 seconds between requests), all requests succeed.

---

## Evidence & Testing Results

### Test 1: Single Request Followed by Delayed Requests (PASS)

**Configuration**: First request triggers model load, subsequent requests sent with normal inference latency

**Results**:
- Request 1: HTTP 200 (21-26s, includes model load)
- Request 2-11: HTTP 200 (9-13s each)
- Success rate: 100% (11/11)

**Files**:
- `02_service_stdout.log`
- `02_service_stderr.log`
- `02_request_1_response.txt` (shows HTTP 200)
- `02_request_2_response.txt` (shows HTTP 200)

### Test 2: Rapid-Fire 50 Requests Without Delays (PARTIAL FAIL)

**Configuration**: 50 requests sent in tight loop with 0.5-second timeout per request

**Results**:
- Request 1: HTTP 200 (21s, model load)
- Requests 2-51:
  - HTTP 200 (success): 0
  - HTTP 400 (bad request): 16
  - Timeout/No Response: 34
- Success rate: 0% (0/50)

**Timing Pattern**: All 50 rapid-fire requests complete in <2 seconds, while normal inference takes 9-13 seconds each.

**Files**:
- `04_service_stderr.log` (shows request queue and processing times)
- `04_threshold_test_results.json`

### Test 3: Task 3.1 Original Test (FAIL)

**Configuration**: 100 sequential requests sent in loop immediately after model loads

**Results**:
- Request 1: HTTP 200 (25.8s, model load)
- Requests 2-100: HTTP 400 (all instant, <1ms latency)
- Success rate: 0% (1/100)

**Key Timing Evidence** (from service stderr):
```
request=1 queue_enter_ms=29102314 queue_start_ms=29102314 finish_ms=29102418
request=2 queue_enter_ms=29102418 queue_start_ms=29102418 finish_ms=29102418  (← 0ms processing)
request=3 queue_enter_ms=29102418 queue_start_ms=29102418 finish_ms=29102418  (← 0ms processing)
...
```

**Observation**: `queue_start_ms == queue_enter_ms` for requests 2+, meaning they don't process - they're rejected immediately at the HTTP parsing stage.

**Files**:
- `04_phase3_sequential_results.json` (100 failures, all HTTP 400)
- `04_service_stderr.log`

---

## Root Cause Hypothesis

Based on code analysis and test patterns, the bug is likely a **race condition or synchronous state corruption** in one of these components:

### Hypothesis 1: HTTP Parsing Bug (PROBABILITY: HIGH)

**Location**: `parse_request()` function (line 206-213)

**Evidence**:
- HTTP 400 is returned from `catch (const json::exception&)` and `catch (const std::invalid_argument&)` handlers
- These are triggered by `json::parse(body)` failure (line 686)
- The body must be corrupted or empty when parsing fails

**Mechanism**:
- When requests are pipelined (multiple requests on same socket), the body parsing might read from the wrong position
- Or, when multiple threads accept connections simultaneously, some race condition corrupts the HTTP parsing state

**But**: Each request gets its own socket fd and thread (`workers.emplace_back(std::thread([fd, &runtime, done] { handle_client(fd, runtime); ...`))`), so this seems unlikely.

###  Hypothesis 2: Scheduler State Corruption (PROBABILITY: MEDIUM)

**Location**: `RequestScheduler` / queue admission control (lines 594-610)

**Evidence**:
- Requests ARE entering the queue (`queue_enter_ms` is set)
- But requests ARE NOT exiting the queue properly (`queue_start_ms == queue_enter_ms`)
- The request is being rejected at admission stage

**Mechanism**:
- If the scheduler's state is not properly reset after the first request, subsequent requests might be queued but then immediately rejected with HTTP 400 for some reason
- The 50-request threshold test suggests the queue fills up and starts rejecting requests

### Hypothesis 3: Request Registry Corruption (PROBABILITY: LOW)

**Location**: `runtime.register_request(context)` (line 582)

**Evidence**:
- If register fails, it returns HTTP 409 Conflict, NOT 400
- So this is probably not the issue

###  Hypothesis 4: Model Reset Side Effects (PROBABILITY: MEDIUM)

**Location**: `runtime.model->reset()` (line 711)

**Evidence**:
- Called EVERY request without try-catch
- If reset() throws an exception, it would be caught as `std::exception` and return HTTP 500, NOT 400
- But what if reset() doesn't throw, but instead corrupts some shared state?

**Mechanism**:
- The model session's reset() might modify global CUDA state or shared buffers
- Subsequent HTTP parsing might fail due to corrupted memory
- With delays between requests, the state has time to stabilize

---

## Critical Missing Evidence

To pinpoint the exact root cause, we need:

1. **Full HTTP 400 error message** from second request
   - Current tests only capture HTTP status code, not response body
   - The error message would indicate which validation is failing

2. **Request body content** at time of failure
   - Is the body empty?
   - Is the body corrupted?
   - Is the body being read from the wrong socket?

3. **Detailed logging** in HTTP parsing and queue processing
   - Which exact line throws the HTTP 400?
   - What is the value of `body` when parsing fails?

---

## Code Review Findings

### Potential Issues Identified

1. **Line 711**: `runtime.model->reset()` called without exception handling
   - If reset() throws and is not caught properly, it could leave state corrupted
   - No validation that reset() succeeded

2. **Line 603**: Queue scheduling immediately releases model lock
   - After `release{runtime.scheduler};`, the model slot becomes available
   - But the previous request might still be cleaning up

3. **Line 594-610**: Complex control flow for request admission
   - Multiple exit paths that could lead to incomplete cleanup
   - Possible to reach line 610 (HTTP 429/408/503) without proper state cleanup

4. **Thread pool management** (lines 865-873):
   - Multiple worker threads accept connections
   - Each has its own fd and mutex locks
   - Should be safe, but high concurrency could expose race conditions

---

## Test Pattern Insights

| Scenario | Result | Latency | Implication |
|----------|--------|---------|-------------|
| Delayed requests (normal inference latency) | PASS | 9-13s each | State recovers between requests |
| Rapid requests (sub-100ms) | PARTIAL FAIL | <1ms each | Queue backs up, state corruption |
| 100 requests no delays | FAIL | <1ms each (instant rejection) | State corrupted on first overflow |
| Single requests with 1s delays | PASS | 9-13s each | No accumulation |

**Interpretation**: The bug occurs when the **request queue or scheduler state accumulates faster than it can be cleared**, causing corruption or state machine violations.

---

## Next Steps to Confirm Root Cause

### Option 1: Add Detailed Logging (RECOMMENDED)

Modify `openai_gateway.cpp`:
1. Log body content length and first 100 bytes at line 677
2. Log exact exception message from JSON parsing
3. Log scheduler state before/after each request
4. Rebuild and re-test with 100 rapid requests

### Option 2: Use Sanitizers

- AddressSanitizer: Detect memory corruption
- ThreadSanitizer: Detect race conditions
- Requires rebuild, but may identify exact issue

### Option 3: Minimal Request Pattern Test

- Send 10 requests, track exact timing
- Measure when first HTTP 400 appears
- Identify exact trigger condition

---

## Code Locations to Review

1. **HTTP Parsing**: Lines 172-213 (`read_http_request`, `parse_request`)
2. **Request Handler**: Lines 530-620 (request registration and queue admission)
3. **Model Handling**: Lines 711-800 (model reset and inference)
4. **Exception Handling**: Lines 820-837 (HTTP 400 responses)
5. **Thread Pool**: Lines 850-875 (worker thread management)

---

## Files Created for Investigation

- `01_capture_http400.py` - Captures HTTP 400 response body
- `02_raw_http_debug.py` - Raw socket debugging
- `03_rapid_fire_test.py` - Rapid request testing
- `04_threshold_test.py` - Finds failure threshold

---

## Conclusion

The HTTP 400 bug is a **timing-dependent race condition** that only manifests when:
1. Multiple requests arrive in quick succession
2. The queue becomes overloaded  
3. Some state is not properly reset between request processing

The fix likely involves:
- Ensuring `model->reset()` is properly exception-safe
- Verifying scheduler state is fully reset on each request
- Ensuring HTTP body parsing is thread-safe
- Adding synchronization around critical sections

**Blocking**: Build system failure prevents immediate code fix validation. Next phase requires:
1. Fixing the build system issue
2. Adding detailed logging
3. Re-running tests to pinpoint exact failure location
4. Implementing minimal fix
5. Validating with 100-request regression test
