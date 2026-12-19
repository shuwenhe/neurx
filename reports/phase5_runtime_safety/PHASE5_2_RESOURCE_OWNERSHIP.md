# Resource ownership

Implemented: PENDING. Unit tested: PASS (scoped). Integration tested: PASS (borrowed reference only). Real-model tested: PASS (borrowed reference only). GPU validated: PENDING. Production accepted: PENDING.

The gateway records request, tenant, shared-session identity, lifecycle identity and monotonic acquisition/release timestamps for its borrowed model-session reference. The borrow stays live through cancellation reset. This does not destroy the session. CPU test `g++ -std=c++17 -pthread -Wall -Wextra -Werror tests/inference_server/resource_ledger_test.cpp -o /tmp/neurx_resource_test && /tmp/neurx_resource_test` exited 0 on 2026-12-18; it checks wrong owner, missing/double release and timestamps. Real-model reference events are in `phase52_cancellation_server.log` and `phase52_tcp_server.log`. Session buffers, shared weights, KV storage and temporary CUDA allocations are not comprehensively ledgered; no complete device allocation/release invariant is claimed.
