# Integration tests

Implemented: PENDING. Unit tested: PASS for the lifecycle, ledger, socket and existing scheduler tests. Integration tested: PASS for the scoped failure-path HTTP test; all remaining scenarios PENDING. GPU validated: NOT RUN. Production accepted: PENDING.

A CPU-only test `tests/inference_server/phase5_lifecycle_http.py` exercises actual HTTP authentication, request registration, serial scheduler admission and invalid-request failure transitions for two tenants; it does not load a model or establish output or KV isolation. It passed with `python3 tests/inference_server/phase5_lifecycle_http.py artifact/build/serving_native/neurx_serve`. Successful inference, queued cancellation, disconnect during generation, ownership under load and active shutdown are NOT RUN.
