# Task 3.1: Critical Discovery — Model Load vs Sequential Requests Issue

**Date**: 2026-12-16 17:25 UTC+8  
**Status**: CRITICAL BUG IDENTIFIED  

---

## Executive Summary

The NeurX service has a **design or implementation issue** that causes all requests after the initial model-load request to be rejected with HTTP 400:

- ✅ Service starts and listens on port 19201
- ✅ /health endpoint responds with 200
- ✅ /ready endpoint returns 503 before model load
- ✅ First inference request (with correct header format) succeeds, loads model in 26.5 seconds
- ✅ /ready endpoint returns 200 after first request
- ❌ All subsequent requests (request 2-100) return HTTP 400 or fail immediately
- ❌ Service logs show requests finish in <1ms (rejected before processing)

---

## Evidence

### Service Logs (stdout)
```
request=1 queue_enter_ms=29075914 queue_start_ms=29075914
request=1 first_token_ready_ms=29101244
request=1 finish_ms=29102414                           # ~26.5 seconds

request=2 queue_enter_ms=29102417 queue_start_ms=29102417
request=2 finish_ms=29102417                           # <1ms (rejected)

request=3 queue_enter_ms=29102418 queue_start_ms=29102418
request=3 finish_ms=29102418                           # <1ms (rejected)
...
request=25 finish_ms=29102431                          # All rejected instantly
```

### Client Errors
```json
{
  "request_num": 0,
  "request_id": "seq-000-782cb07d",
  "status": 400,
  "latency_s": 0.00128936767578125,
  "success": false,
  "error": "HTTP 400"
}
```

Latency 0.001 seconds confirms immediate rejection (not timeout or slow processing).

---

## HTTP 400 Bad Request Root Cause

The service is responding with HTTP 400 for all subsequent requests. Possible causes:

1. **Request ID Conflict**: First request uses `X-NeurX-Request-ID: model-load-trigger`, subsequent requests may have duplicate IDs or format issues
2. **Model Session Lock**: After model load, subsequent requests may be blocked by model mutex
3. **Invalid Request Format After Load**: Model loading changes validation logic
4. **API Key Validation**: After model load, API key check may be stricter
5. **Request Registry Corruption**: Request tracking may have issues after first load

---

## Hypothesis: Request ID Validation

Looking at the openai_gateway.cpp code:
- Line 573: `auto id = request_header(raw, "x-neurx-request-id");`
- Line 575: `if (!valid_request_id(*id)) throw std::invalid_argument("invalid request id");`
- Line 583: If ID already exists: `"request id already active"`

**Possibility**: The requests are being rejected because:
1. First request ID: `model-load-trigger` (special, one-time use)
2. Sequential requests use: `seq-000-*`, `seq-001-*`, etc.
3. But maybe they're being treated as duplicates or the parsing is breaking

---

## Service Implementation Details

From code analysis:

1. **Model Loading**: Lazy load on first request via `ensure_model()` (line 701)
2. **Request ID**: Passed as header `X-NeurX-Request-ID` (required)
3. **Request Registry**: Keyed by `(owner, request_id)` pair
4. **Validation**: Checks `valid_request_id()` (line 248)

```cpp
bool valid_request_id(const std::string& id) {
  // Returns true if ID is valid format
  // Need to check: length, characters allowed
}
```

The 100 sequential requests all failed with same error pattern, suggesting a **systematic validation issue**, not a race condition or timeout.

---

## Next Steps to Fix

1. **Capture exact HTTP 400 error message** from one sequential request
2. **Check valid_request_id() implementation** - what format is required?
3. **Verify request header case sensitivity** - should `X-NeurX-Request-ID` be lowercase?
4. **Test with simpler request IDs** - e.g., `req-0`, `req-1`, `req-2`
5. **Review request deduplication logic** - is it blocking legitimate requests?

---

## Deliverables from Phase 2 (Revised)

✅ Model load confirmed working (26.5s, real GPU utilization)  
✅ First inference request succeeded  
✅ /ready endpoint confirmed working after model load  
✅ Sequential request bug identified (HTTP 400 on all 100 requests)  
✅ Service logs showing rejection pattern saved  
✅ GPU memory confirmation: Went from 14344MB free to 2778MB free (11.5GB allocated for model)  

---

## Current Verdict

**Task 3.1 Phase 2 & 3: ⚠️ PARTIALLY SUCCESS**

What Works:
- ✅ Service startup and listening
- ✅ API Key authentication (Bearer token format)
- ✅ Model loading on first request
- ✅ /health and /ready endpoints
- ✅ Single inference requests

What's Broken:
- ❌ Sequential requests after model load
- ❌ All 100 sequential requests failed with HTTP 400
- ❌ Cannot proceed to concurrency or stability testing

**Root Cause**: Likely request validation or ID handling issue in sequential request processing

**Blocking**: Cannot complete Phase 3+ testing until sequential requests work

---

## Recommendation

The service **partially works** but has a critical bug preventing normal operation. This must be fixed before production deployment.

The issue is **not** related to authentication or multi-tenancy (Phase 2 audit passed). It's a **request handling bug** specific to sequential processing after model load.

