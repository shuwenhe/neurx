# Phase 5.2 production runtime acceptance

**Overall: PENDING** — mandatory production safety and acceptance evidence is missing. This report is a scoped continuation, not a release certification. Date: 2026-12-18, Asia/Shanghai.

## Revision and configuration

Repository HEAD: `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; the working tree was already dirty with production lifecycle changes and tests when this work began. The existing executable tested by the cancellation rerun had SHA-256 `f01d8161fc407a6b976479360c0dc708ad1d9e07fcec9f2fc5657d2ee0416239`; it reflects uncommitted changes, not HEAD alone. The rebuilt target-run binary SHA-256 is `12c492ba50486fecc59fe6ad1301ee92b190002e3c76a2f2ab24358e5589439c`; its run directory records the working-tree status. Model: `/app/shuwen/model/Qwen3.6-35B-A3B`, BF16 checkpoint; config SHA-256 `93a4693fa9d8392fbfccd4b3c9873f4bfdcb14fdede978b123d07d19675efe99`, index SHA-256 `41b9356101ebf8e7519e150dc811f80c4226e727301fbb032b890f006ed0be83` (previous recorded evidence). RTX 4060 Ti, driver 580.196.07, nvcc 12.0; desktop GPU processes were present and untouched.

## Architecture and ownership

```text
HTTP -> authentication -> (tenant, request) registry -> serial scheduler
     -> shared model session -> session KV/recurrent state -> CUDA -> cleanup -> terminal
```

```text
runtime owns model weights + persistent session / KV buffers
request owns lifecycle identity; borrows shared session during execution
scheduler grants one active slot; a guard releases it
```

There is one mutable session and GPU execution is serialized; a queued request is not simultaneous inference. The current ledger records a logical borrowed model reference, not comprehensive CUDA allocations, streams, events, workspaces, scheduler slots or KV leases. Successful model execution includes a device-to-host copy; reset paths include device synchronization in relevant components, but exceptional paths have not been comprehensively proven safe. Cancellation is cooperative at gateway execution boundaries, not immediate GPU preemption. A reset failure is recorded as FAILED in the existing cancellation path. Exactly-once ownership, fencing, cache isolation and shutdown remain unproven across the full path.

## Changes and reproduction

Pre-existing uncommitted changes in `src/serving/native/openai_gateway.cpp`, `serving_socket.c`, `request_lifecycle.h`, `resource_ledger.h`, and `tests/inference_server/` were preserved. This continuation adds `scripts/phase5_2_production_acceptance.sh` and the `phase5-2-production-acceptance` make target. The target builds the production gateway, saves revision/status/hash and scoped HTTP, cancellation and TCP logs to a fresh directory, and deliberately returns nonzero even if those probes pass: the remaining mandatory acceptance suite is not implemented. Set `NEURX_PHASE52_MODEL` to change the checkpoint and `NEURX_PHASE52_LOG_ROOT` to change the evidence root. The real-model scripts check GPU availability before launching and do not stop unrelated processes.

```sh
make build-openai-gateway
make phase5-2-production-acceptance
python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B /tmp/phase52-cancellation-server.log
python3 tests/inference_server/phase52_tcp_model.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B /tmp/phase52-tcp-server.log
```

The individual scripts require new server-log paths and their documented GPU admission conditions. Raw current-run logs: `cancellation_probe.log`, `cancellation_server.log`, `host_tests.log`, and `tsan_host_retry.log` alongside this report. The target run `run.9EGKAYtx/` contains its build, binary hash, HTTP, cancellation, TCP, and status logs. The target completed its scoped probes and returned make exit 2 intentionally because the full gate remains pending. Prior detailed evidence, commands and TCP logs are in `../phase5_runtime_safety/`.

## Evidence and limits

The current real-model cancellation probe completed with exit 0: two baseline HTTP requests, a cancelled request, a queued request and a subsequent request; four successful one-token responses returned `hello`. Cancellation returned 202 and the inference returned 409. Ledger events show CANCELLATION_PENDING at 691287 ms, CANCELLED at 694276 ms, and the borrowed reference released at 694276 ms: **2.989 s** from recorded cancellation state to terminal state. This is one observation and does not identify prefill versus decode. These requests all used the default tenant; the queued request does not demonstrate two-tenant isolation. Server exited 0. GPU usage was 1408 MiB before and 1409 MiB after shutdown; this is not a peak measurement or a leak test. The separately run lifecycle and ledger CPU tests and production HTTP authentication/failure-path test exited 0 (`host_tests.log`).

The target run and earlier TCP production evidence record active and queued RST cancellation and successful response to a write half-close. FIN alone cannot reliably distinguish abandonment from a legitimate half-close; failed-write and complete disconnect behavior are not fully accepted. Earlier CPU lifecycle ASan passed; TSan exited 66 with `FATAL: ThreadSanitizer: unexpected memory mapping` according to the prior report. A fresh retry reproduced exit 66 and preserved the diagnostic in `tsan_host_retry.log`; an earlier attempt exited 139 without a TSan diagnostic. No production-path ASan, TSan, or Compute Sanitizer result is claimed. Prior in-run GPU sample was 12903 MiB used, not a measured peak. No current TTFT/TPOT percentile or throughput benchmark exists.

## Acceptance matrix

| Item | Status | Evidence or remaining work |
|---|---|---|
| Real-model HTTP inference | PASS | Scoped one-token deterministic responses above. |
| Real-model SSE inference | PENDING | Fake-backend SSE exists; real-model SSE not established. |
| Explicit cancellation and subsequent inference | PASS | Scoped single cancellation and recovery above; phase unknown. |
| Queue, prefill, decode, SSE, timeout, shutdown, repeated and concurrent cancellation | PENDING | Full individual scenarios and latency distributions absent. |
| RST and half-close | PASS | Scoped prior real-model TCP test; see prior TCP report and raw logs. |
| FIN, disconnect and failed socket writes | PENDING | Distinguish semantics and exercise supported paths. |
| Authenticated two-tenant isolation with duplicate IDs and deterministic baseline | PENDING | Current real-model A/B labels are both default tenant. |
| Ownership, cleanup, registry and CUDA fencing invariants | PENDING | Borrowed reference only; full allocation and failure-path audit required. |
| No unexplained memory growth | PENDING | Stage samples, repetition and allocation accounting absent. |
| Production ASan | PENDING | CPU-only lifecycle test does not establish production safety. |
| Production TSan | BLOCKED | Host test failed to start due to unexpected memory mapping; retry log preserved. Production-path TSan remains unverified. |
| Compute Sanitizer memcheck, racecheck, initcheck, synccheck | PENDING | Not run on production path. |
| 1/2/4/8/16-client mixed stress and 100 operations | PENDING | Not run. |
| 60-minute real-model stability | PENDING | Not run. |
| Health, ready, metrics, models, chat endpoints | PENDING | Endpoints exist; requested metric coverage and confidentiality not fully validated. |
| Existing text and multimodal regression | PENDING | Full regression not run. |
| Reproducible complete acceptance | PENDING | Target runs scoped probes and fails closed; missing scenarios must be implemented. |

Next engineering task: instrument and test the actual scheduler/session cleanup boundary, including fencing and reset failure, then extend the real-model harness to two authenticated tenants using identical request IDs and a deterministic baseline. Only after those invariants are established should the missing sanitizer, memory and staged stability gates be run and the target allowed to report acceptance.
