# Phase 5.4.3 initial audit

PENDING: working tree contains tracked and untracked modifications; no existing changes were reset. Hardware: RTX 4060 Ti 16 GiB, driver 580.196.07.

`git status --short` exit 0

```text
 M backend/platform/cuda/hybrid_deltanet_bf16.cu
 M makefile
 M src/serving/native/openai_gateway.cpp
 M src/serving/native/serving_socket.c
?? reports/phase5_2_production_runtime/
?? reports/phase5_runtime_safety/
?? scripts/phase5_2_production_acceptance.sh
?? src/serving/native/request_lifecycle.h
?? src/serving/native/resource_ledger.h
?? src/serving/native/session_health.h
?? tests/inference_server/phase52_isolation_test.cpp
?? tests/inference_server/phase52_model_cancellation.py
?? tests/inference_server/phase52_tcp_model.py
?? tests/inference_server/phase53_build_injection.py
?? tests/inference_server/phase53_decode_cancel.py
?? tests/inference_server/phase53_model_load_failure.py
?? tests/inference_server/phase53_nonstream_failure.py
?? tests/inference_server/phase53_reset_failure.py
?? tests/inference_server/phase53_scheduler_health_test.cpp
?? tests/inference_server/phase541_sync_failure.py
?? tests/inference_server/phase542_active_shutdown.py
?? tests/inference_server/phase542_multi_quarantine.py
?? tests/inference_server/phase543_retention.py
?? tests/inference_server/phase54_scheduler_shutdown_test.cpp
?? tests/inference_server/phase5_lifecycle_http.py
?? tests/inference_server/phase5_real_model_probe.py
?? tests/inference_server/request_lifecycle_test.cpp
?? tests/inference_server/resource_ledger_test.cpp
?? tests/inference_server/session_health_test.cpp
?? tests/inference_server/socket_disconnect_test.c
?? tests/inference_server/tcp_disconnect_test.c
```

`git rev-parse HEAD` exit 0

```text
fb87d220c60c88f7c6e261c3b53f5432d2c1a126
```

`git diff --stat` exit 0

```text
 backend/platform/cuda/hybrid_deltanet_bf16.cu |  15 +-
 makefile                                      |   7 +
 src/serving/native/openai_gateway.cpp         | 245 ++++++++++++++++++++------
 src/serving/native/serving_socket.c           |   2 +-
 4 files changed, 215 insertions(+), 54 deletions(-)
```

`git diff --check` exit 0

```text
```

`sha256sum artifact/build/serving_native/neurx_serve` exit 0

```text
f7975df9f56335b78083887b29ea41fd2ebda061d0026e09a685e727039b061e  artifact/build/serving_native/neurx_serve
```

`rg -n "cudaMalloc|cudaFree|cudaFreeAsync|cudaMallocAsync" backend/platform/cuda src` exit 0; raw `/tmp/neurx543_audit_5.log`.

`rg -n "cudaStreamCreate|cudaStreamDestroy|cudaEventCreate|cudaEventDestroy" backend/platform/cuda src` exit 0; raw `/tmp/neurx543_audit_6.log`.

`rg -n "cudaDeviceSynchronize|cudaStreamSynchronize|cudaEventSynchronize" backend/platform/cuda src` exit 0; raw `/tmp/neurx543_audit_7.log`.

`include` does not exist at repository root; CUDA sources are under `backend/platform/cuda`. See CUDA_RESOURCE_LIFETIME_AUDIT.md for owner map and outstanding unknowns.
