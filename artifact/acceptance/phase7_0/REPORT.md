# NeurX Phase 7.0 Native OpenAI-Compatible Server

Date: 2026-12-15

## Executable Evidence

| Item | Status | Evidence |
|---|---|---|
| Native gateway build | PASS | `make build-openai-gateway` produced `artifact/build/serving_native/neurx_serve` with CUDA/C++ native runtime sources |
| HTTP socket server | PASS | Server listened on `127.0.0.1:8001` and accepted sequential HTTP requests |
| Health endpoint | PASS | `GET /health` returned HTTP 200 and the model-ready state |
| Readiness endpoint | PASS | Returned HTTP 503 before model load and HTTP 200 after first real inference |
| Models endpoint | PASS | `GET /v1/models` returned the real loaded model name `Qwen3.6-35B-A3B` |
| Real CUDA text inference | PASS | SDK request returned `2 + 2 equals **4**` and real usage token counts |
| Official OpenAI Python SDK | PASS | SDK 1.109.1 returned `SyncPage[Model]` and real chat completions |
| Real-time SSE streaming | PASS | SDK streamed incremental Chinese text and a final `length` finish reason |
| Base64 multimodal API | PASS | Base64 JPEG red card produced a real red-image description |
| Session/request isolation | PASS (limited) | Independent text requests and a no-history identifier request did not inherit prior state |
| Error recovery | PASS (limited) | External image URLs, unsupported temperature, malformed JSON and invalid images returned OpenAI-style 400/500 JSON |
| Runtime metrics | PASS | Metrics remained connected to real counters; model load count reached `1` |
| Protocol fake backend | PASS | Health, models and SSE format test passed; explicitly not a production inference result |

## OpenAI SDK Evidence

The official SDK was run from `/home/shuwen/.venv`, version `1.109.1`.

Verified:

- `client.models.list()` returned `Qwen3.6-35B-A3B`
- Non-streaming English chat returned real generated text and usage
- Non-streaming Chinese chat returned real generated text
- System and assistant/user message history were parsed
- Multi-message identifier recall completed without implicit session state
- SDK streaming returned incremental assistant content and a final chunk

## Real Chat Evidence

Representative real outputs:

- `What is 2 + 2?` -> `2 + 2 equals **4**.`
- `What is 3 + 3?` -> `6`
- Red JPEG, `What color is this image?` -> `The image is **red**.`
- Chinese request produced incremental AI introduction text and completed with `finish_reason=length`

These outputs came through the native `Qwen35ModelSession` CUDA path.

## Runtime Metrics

Observed after real and test requests:

- `neurx_model_load_count=1`
- `neurx_prompt_tokens_total` and `neurx_generated_tokens_total` recorded actual request usage
- `neurx_active_requests=0`
- `neurx_queued_requests=0`

The model was initialized once and reused across requests.

## Error and Queue Evidence

- Unsupported temperature returned `unsupported parameter`
- External image URLs were rejected
- Malformed JSON returned an invalid-request error
- Corrupted image content returned an inference error
- Concurrent chat requests received `queue_full` instead of concurrent model mutation
- Invalid requests did not terminate the server

## Scope and Remaining Work

NOT VERIFIED:

- EOS natural completion for a broad prompt set
- Stop-sequence token trimming in a formal test
- Full 20-request performance benchmark
- 10-cycle image replacement benchmark
- Concurrent 2/4-client benchmark
- Allocation-failure recovery
- CUDA memcheck on the gateway binary
- ASan/UBSan on gateway input paths
- Multi-image, video and audio content
- External image URL support
- Authentication

NOT COVERED:

- Full production continuous batching
- Formal production load/latency P50/P95 benchmark

## Production Readiness

**NOT VERIFIED**

The native HTTP gateway and real Qwen text/multimodal inference path are working, but the Phase 7.0 matrix is not complete without formal security, concurrency, sanitizer and sustained benchmark evidence.
