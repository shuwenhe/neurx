# Request isolation

Implemented: PENDING. Unit tested: PASS (scoped). Integration tested: PASS (serialized A/B scenario). Real-model tested: PASS (serialized A/B scenario). GPU validated: PENDING. Production accepted: PENDING.

CPU test `g++ -std=c++17 -pthread -Wall -Wextra -Werror tests/inference_server/phase52_isolation_test.cpp -o /tmp/neurx_isolation_test && /tmp/neurx_isolation_test` exited 0 on 2026-12-18. The real-model cancellation probe cancelled A while B queued; B subsequently completed with `hello`, and A's reference was released. The model and KV buffers remain shared and execution serialized. Independent sessions, simultaneous CUDA execution and comprehensive cache contamination tests remain PENDING.
