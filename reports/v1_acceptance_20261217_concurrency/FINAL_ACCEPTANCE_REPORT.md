# NeurX inference server acceptance — 2026-12-17

**Overall: PENDING. No production-readiness claim.** Tested Git HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Existing serving binary SHA-256 `1fc468e8333e981370a3fad7f65ee09975aa71355a841fcd9624bad79b31080a`; the exact source-to-binary build equivalence was not independently established. Hardware: NVIDIA GeForce RTX 4060 Ti, 16,380 MiB, driver 580.196.07, driver-reported CUDA 13.0; desktop processes shared the GPU. Checkpoint `/app/shuwen/model/Qwen3.6-35B-A3B` has configured bfloat16 dtype. The gateway constructs the session with context length 2048. See `00_environment.json`.

## Acceptance status

| Item | Result and limits | Evidence |
| --- | --- | --- |
| Corrected sequential inference | **PASS for tested prompt:** warm-up plus 100/100 HTTP 200 with exact `1, 2` output. Mean 11.83 s, median 11.68 s, p95 12.48 s, max 19.34 s. The separate harness exercised the same endpoint and supported parameter; it did not invoke the original legacy runner. | `01_corrected_sequential_test.json`, `service_stderr.log` |
| Ten concurrent clients | **PASS for limited arithmetic workload:** 10/10 correct nonempty answers, no errors or 429, 101.29 s elapsed, mean 61.15 s, median 61.58 s, p95/max 101.28 s, throughput 0.0987 requests/s. Ten IDs unique. One active model session, others queued. Per-client server queue timings and GPU peak were not measured in this run. | `02_concurrent_10_clients.json`, `03_request_isolation.json`, `service_stderr.log` |
| Request isolation | **PARTIAL:** answers match their prompts; two answer pairs coincide, so this cannot prove every mix-up or session leakage is absent. Tenant output isolation is untested. | `03_request_isolation.json` |
| Queue | **PASS for tested configuration:** capacity 2, timeout 2000 ms: one active 200, two queue timeouts 408, one queue-full 429, then queue drained. Default-source configuration is 32 queued and 600000 ms; this run does not prove every setting, FIFO in all races, or max throughput. | `04_queue_behavior.json`, `queue_service_stderr.log` |
| Cancellation and disconnect | **PARTIAL:** queued and active explicit cancellation accepted; active non-streaming request returned 409, streaming request sent `request_cancelled` then `[DONE]`; repeated/after-completion cancel returned 404. Queued and active socket resets drained metrics and a subsequent request returned 200. Five one-token completion attempts all returned late 404, so both sides of the completion race were not established. Prefill phase timing, direct registration and GPU release remain unproven. | `05_cancellation.json`, `05_disconnect.json`, `06_multi_tenant.json`, `disconnect_server_stderr.log` |
| Multi-tenant | **PARTIAL:** tenant A could not cancel tenant B's queued request (404), while B could (202). Broader concurrent output ownership, information leakage, and inspection remain untested; no request-inspection route was identified. | `06_multi_tenant.json` |
| 30-minute soak | **PARTIAL:** 1816.86 s, 86/86 HTTP 200 and nonempty output, no recorded transport errors, server alive; all responses were capped at `1, 2, 3, 4`, not complete answers to the prompt. Mean latency 21.13 s, median 21.12 s, p95 21.55 s, max 21.78 s. Failed-request counter did not rise in sampled interval. 121 soak samples: global GPU 12841–13357 MiB (desktop shared), server RSS 364508 KiB throughout. This does not prove absence of GPU/KV/registry leaks; sample interval is 15 s. | `07_soak_test.json`, `performance_soak_samples.json`, `perf_service_stderr.log` |
| Sanitizers | **PARTIAL/BLOCKED:** host scheduler unit passed ASan+UBSan. One UBSan host-instrumented real-model request returned `5`, exited 0 without diagnostics. Full-server ASan build passed but real model returned 503 `model_not_ready: out of memory`. Compute Sanitizer exited 255 before readiness and before the first instrumented API call. CUDA memcheck/synchronization and broader sanitizer coverage remain unproven. | `08_sanitizer_results.json`, `asan_real_result.json`, `ubsan_real_result.json`, `compute_sanitizer_result.json`, corresponding logs |
| OpenAI Python SDK | **PARTIAL:** SDK 3.72.0 model list, auth rejection, non-streaming `5`, streaming `7`, invalid-temperature 400, and two default-queue concurrent answers `3` and `4` observed. In the intentional 2-second queue configuration a second concurrent call returned 408. SDK-specific cancellation is untested. | `09_openai_sdk.json`, `09_openai_sdk_default_queue.json` |
| Performance baseline | **RECORDED with limitations**, below. | `10_performance_baseline.json`, `10_performance_summary.json`, `performance_soak_samples.json` |

## Performance baseline

Warm-up was one non-streaming request. Measured workload used the same 30-token prompt, greedy temperature 0, ten output tokens maximum, streaming, and a single serial model session with default queue configuration. All 25 outputs were the truncated text `1, 2, 3, 4` (the prompt asked for five numbers), so these measurements do not establish full-answer correctness. TTFT is submission to first content chunk and includes queueing; TPOT is the mean between first and last content chunks. Tokens/s is aggregate content chunks divided by batch wall time. GPU memory is a sampled global maximum in MiB, not a continuous or process-specific peak. p95/p99 use nearest-rank; sample sizes are too small for robust tail estimates.

| Clients | Valid nonempty | Mean s | p50 s | p95 s | p99 s | Mean TTFT s | Mean TPOT s | Requests/s | Output tokens/s | Sampled GPU MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1/1 | 20.36 | 20.36 | 20.36 | 20.36 | 13.68 | 0.74 | 0.0491 | 0.491 | 13193 |
| 2 | 2/2 | 31.75 | 31.75 | 42.21 | 42.21 | 25.27 | 0.72 | 0.0474 | 0.474 | 13323 |
| 4 | 4/4 | 52.17 | 52.02 | 83.79 | 83.79 | 45.70 | 0.72 | 0.0477 | 0.477 | 13204 |
| 8 | 8/8 | 94.97 | 94.86 | 168.87 | 168.87 | 88.48 | 0.72 | 0.0474 | 0.474 | 13278 |
| 10 | 10/10 | 114.81 | 114.70 | 208.89 | 208.89 | 108.42 | 0.71 | 0.0479 | 0.479 | 13382 |

## Changes and evidence corrections

- `tests/inference_server/task3_1/run_phase2_phase3_model_load.py`: changed temperature 0.7 to 0.0 after verifying gateway validation; suppresses key logging and metadata, creates a unique report directory, records bodies, rejects empty/malformed output, and requires 100/100 successes. Synthetic checks verified that empty and malformed JSON outputs fail and 99 valid plus one empty fails; these checks do not replace the real-model run.
- The prior untracked `05_fixed_100_requests.json` and `FINAL_ROOT_CAUSE_ANALYSIS.md` were preserved. An addendum to the latter corrects claims: previous 100-request JSON counted HTTP status without output validation; threshold raw data contains 34 client TIMEOUTs and 16 HTTP 429s, not 35 HTTP 200s. The report's production-ready claim is unsupported by that evidence.
- No gateway or inference runtime changes were made. Historical evidence was not overwritten; no commits or pushes were made.

## Commands and reproduction

All commands were run from `/app/shuwen/neurx` unless noted. Runners create their outputs exclusively in their own report directory; for a repeat, copy the runner files to a **new empty directory** first. Temporary keys are generated internally and not written to reports. Paths and ports shown in the environment/result JSON are from the actual run.

```bash
python3 -u reports/v1_acceptance_20261217_concurrency/run_acceptance.py
python3 -u reports/v1_acceptance_20261217_concurrency/run_queue_isolation.py
python3 -m pip install --target /tmp/neurx-acceptance-openai openai
python3 -u reports/v1_acceptance_20261217_concurrency/run_compute_sanitizer.py
python3 -u reports/v1_acceptance_20261217_concurrency/run_performance_soak.py
python3 -u reports/v1_acceptance_20261217_concurrency/run_disconnect.py
bash reports/v1_acceptance_20261217_concurrency/build_asan.sh
python3 -u reports/v1_acceptance_20261217_concurrency/run_asan_real.py
bash reports/v1_acceptance_20261217_concurrency/build_ubsan.sh
python3 -u reports/v1_acceptance_20261217_concurrency/run_ubsan_real.py
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -pthread tests/inference_server/request_scheduler_test.cpp -o /tmp/neurx-scheduler-asan-ubsan
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 /tmp/neurx-scheduler-asan-ubsan
```

Build and runtime logs contain the corresponding execution outcomes. The ASan build ran concurrently with the separate disconnect check after the soak. GPU and RSS sampling began during the performance stage; sampled GPU values include other GPU processes.

## Next engineering priority

Resolve full-model sanitizer blockers on a suitable environment, instrument or expose request/registry and KV-cache lifecycle to verify cleanup, and complete concurrent multi-tenant output isolation plus cancellation/completion races. Repeat the benchmark with an output budget sufficient for a complete answer and adequate repetitions for latency percentiles. Keep overall acceptance **PENDING** until every required criterion has evidence.
