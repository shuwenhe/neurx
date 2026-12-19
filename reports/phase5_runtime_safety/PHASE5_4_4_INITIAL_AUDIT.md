# Phase 5.4.4 initial audit

PENDING: Initial HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; initial production binary `590ae94a69f73eaae2517ceccf62c225a24248dea2b8fafdb635b5c840aa215b`. Existing tracked/untracked work was preserved. Initial read-only status was captured before this report; the following reflects the workspace after the targeted attention edit.

`git status --short` exit 0

```text
 M backend/platform/cuda/hybrid_attention_cuda.cu
 M backend/platform/cuda/hybrid_deltanet_bf16.cu
 M backend/platform/cuda/qwen35_model_session.cu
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
?? tests/inference_server/phase544_mrope_retention.cu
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

`git diff --check` exit 0

```text
```

`sha256sum artifact/build/serving_native/neurx_serve` exit 0

```text
590ae94a69f73eaae2517ceccf62c225a24248dea2b8fafdb635b5c840aa215b  artifact/build/serving_native/neurx_serve
```

`rg -n "cudaMalloc|cudaFree|cudaFreeAsync|cudaMallocAsync|cudaStreamCreate|cudaStreamDestroy|cudaEventCreate|cudaEventDestroy|cudaDeviceSynchronize|cudaStreamSynchronize|cudaEventSynchronize" backend/platform/cuda src` exit 0, 140 lines, raw `phase544_cuda_audit.log`. Root `include` directory does not exist. Prior detailed map: CUDA_RESOURCE_LIFETIME_AUDIT.md.
