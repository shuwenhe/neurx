# Resource ledger

Implemented: PENDING. Unit tested: PASS for duplicate acquisition, wrong owner, missing release and duplicate release. Integration tested: PENDING. GPU validated: NOT RUN. Production accepted: PENDING.

The per-request ledger records acquisition and release of the actual borrowed model-session reference in the gateway and checks outstanding references on unregister. It intentionally does not label shared model buffers as request allocations. The Phase 4.3 diagnostic ledger was inspected; it is an offline accounting prototype and was not directly adopted as a second lifecycle authority. Streams, events, device buffers and KV allocations have not been instrumented or verified; the requested complete production ledger is not implemented. Test: `g++ -std=c++17 -pthread -Wall -Wextra -Werror tests/inference_server/resource_ledger_test.cpp -o /tmp/neurx_resource_test && /tmp/neurx_resource_test`.
