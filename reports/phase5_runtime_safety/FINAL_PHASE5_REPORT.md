# Phase 5 report

Overall acceptance: PENDING. Phase 5.1 production acceptance: PENDING. Implemented: PENDING. Unit tested: PASS for the scoped tests below. Integration tested: PASS for the scoped HTTP failure-path test below. GPU validated: NOT RUN. Production accepted: PENDING.

Baseline: `main`, HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; the existing untracked reports were preserved. No commit was created. `INITIAL_AUDIT.md` records baseline hashes and environment. Source changes: `src/serving/native/openai_gateway.cpp`, `serving_socket.c`, new `request_lifecycle.h` and `resource_ledger.h`. Added tests under `tests/inference_server/`: `request_lifecycle_test.cpp`, `resource_ledger_test.cpp`, `socket_disconnect_test.c`, `phase5_lifecycle_http.py`.

The real gateway now uses an owner-bound, mutex-protected lifecycle for admitted inference requests, and records a borrowed model-session reference. The scheduler and model remain serialized. Socket polling recognizes full hangup. These changes do not establish the required complete resource ledger, reliable TCP disconnect detection, successful CUDA cancellation, or independent session/cache isolation. Lifecycle coverage excludes requests rejected before registration; cleanup/reset failures and all shutdown races need further verification. The existing model reference ledger does not instrument streams, events, device buffers or KV-cache allocations.

Validation:

- `make build-openai-gateway`: PASS, exit 0; nvcc emitted two unused-function warnings in `hybrid_moe_bf16.cu`. Built binary SHA-256: `bab1307cee40d1324ce3ad9aed0e81f64d2d03ee2164ee9a81404a8d27192ee7`.
- Lifecycle, resource ledger, socket-pair and existing scheduler CPU tests: PASS, commands in phase reports. The lifecycle and ledger tests initially failed to compile because their new headers did not exist; the socket test initially failed its hangup assertion.
- `python3 tests/inference_server/phase5_lifecycle_http.py artifact/build/serving_native/neurx_serve`: PASS for two tenant-authenticated invalid requests through real HTTP, registry and scheduler; no model loaded.
- `NEURX_SERVER_BINARY="$PWD/artifact/build/serving_native/neurx_serve" python3 tests/inference_server/security/auth_smoke.py`: PASS.
- `python3 test/openai_sse_streaming_test.py artifact/build/serving_native/neurx_serve artifact/build/serving_native/openai_gateway_fake_backend`: PASS for the fake backend only.
- Real model inference, actual GPU cancellation, CUDA resource accounting, compute sanitizer, ASan, TSan, performance baseline and two-session CUDA isolation: NOT RUN. No performance, peak memory or sanitizer success is claimed.

See the individual reports for limitations and architecture comparison. Further work must exercise successful generation and cancellation through the real gateway, instrument actual CUDA ownership, resolve cleanup and shutdown races, validate independent request cache isolation, and run the prescribed GPU and stress suite before acceptance. The command sandbox could not start (`bwrap: Can't mkdir /app/.git: Permission denied`); commands used the approved fallback.

## Phase 5.2 continuation — 2026-12-18

Overall acceptance: PENDING. Implemented: PENDING. Unit tested: PASS (scoped). Integration tested: PASS (scoped). Real-model tested: PASS (scoped). GPU validated: PENDING. Production accepted: PENDING.

The recovered first real-model probe returned `hello` and exited 0. A subsequent real-model test returned `hello` for two sequential requests, cancelled request A, observed its CANCELLED state and borrowed-reference release, then successfully served queued B and a post-cancellation request. A separate real TCP run observed active and queued RST cancellation and a successful write-half-close response. These are scoped results, not complete CUDA or disconnect acceptance. See PHASE5_2_REAL_MODEL_CANCELLATION.md and PHASE5_2_TCP_DISCONNECT.md for commands and logs.

Binary SHA-256 `f01d8161fc407a6b976479360c0dc708ad1d9e07fcec9f2fc5657d2ee0416239`. GPU RTX 4060 Ti, driver 580.196.07, CUDA reported 13.0; no inference process was observed before experiments. PID 2856 was independently checked as the user-owned GNOME remote desktop executable with matching command line; it was not stopped. GPU admission required 13824 MiB free: 12 GiB configured session budget, 512 MiB configured headroom and 1 GiB extra margin. The BF16 checkpoint's 75 GiB disk size is not a GPU allocation estimate. GPU memory before/after and model hashes are in the test reports. One in-run memory reading was 12903 MiB used; peak was not measured.

The CPU lifecycle ASan test passed; TSan failed to start with an unexpected memory mapping. Compute Sanitizer, decode-specific cancellation, FIN cancellation, comprehensive device allocation accounting, independent CUDA sessions, stress and full regression remain NOT RUN or PENDING. Shared KV buffers are session-owned. The normal command sandbox still fails to start; approved fallback commands were used. No commit was made.

## Current-binary recheck — 2026-12-18

Overall Phase 5: PENDING. This is a scoped recheck, not acceptance of Gates A–I. Source HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; working tree had modified `makefile`, `src/serving/native/openai_gateway.cpp`, and `src/serving/native/serving_socket.c`, plus untracked lifecycle/ledger headers, tests, reports, and acceptance script. The existing production binary SHA-256 was `12c492ba50486fecc59fe6ad1301ee92b190002e3c76a2f2ab24358e5589439c`, different from the earlier reported binary; its correspondence to the current source was not established. Model config SHA-256 `93a4693fa9d8392fbfccd4b3c9873f4bfdcb14fdede978b123d07d19675efe99`; safetensors index SHA-256 `41b9356101ebf8e7519e150dc811f80c4226e727301fbb032b890f006ed0be83` (these do not fingerprint every weight shard). GPU: RTX 4060 Ti 16,380 MiB, driver 580.196.07. The probe verified the user-owned GNOME remote desktop compute process PID 2823, 122 MiB, before admission; it was not stopped.

Command, exit 0:

```sh
python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase52_current_server.log > reports/phase5_runtime_safety/phase52_current_probe.log 2>&1
```

Four non-streaming responses returned HTTP 200 and `hello`. An explicit cancellation returned 202, the request returned 409, and its logged lifecycle reached CANCELLED; queued B and a later request then returned `hello`. The logged reference was released after the terminal event. The server exited 0. GPU usage was 1246 MiB before and 1249 MiB afterward; these snapshots are neither allocation-level leak evidence nor peak measurements. The probe does not prove the precise cancellation phase, decode cancellation, queued cancellation, streaming, or session identity. Raw evidence: `phase52_current_probe.log` and `phase52_current_server.log`.

A code review identified a mandatory unresolved safety defect: in `openai_gateway.cpp`, cancellation reset failure transitions the request to FAILED but does not quarantine the shared session; `ensure_model()` can still return the loaded session. The failure branch also sends a cancellation response for an explicit request even though reset failed. `Qwen35ModelSession::reset()` marks the session unusable while resetting, but a later successful reset restores usability, so that flag alone is not a persistent gateway quarantine. This finding is based on source inspection, not an injected-failure runtime test. Gate D and release readiness remain PENDING. Allocation ownership, full sanitizer validation, repeated serving, and the performance baseline remain PENDING or NOT RUN; the scoped probe does not satisfy them. No new production fix or full acceptance harness was completed in this recheck.

## Phase 5.3 — session quarantine continuation

Phase 5: PENDING. The production gateway now has a serialized, mutex-protected health owner and fails closed on reset or session-use errors. Cancellation reset failure quarantines the session, records FAILED, and reports a cleanup error; future requests receive 503 until controlled restart. Logical borrowed references are released before the terminal transition. In-process recovery from a failed reset is not enabled. See `SESSION_HEALTH_STATE_MACHINE.md`, `CANCELLATION_FAILURE_HANDLING.md`, and `SESSION_RECOVERY.md`.

HEAD, working-tree hashes, exact build command and binary hashes are in `BINARY_PROVENANCE.md`. Rebuilt production SHA-256 `33604d28dca761975263f315c73023934433e5995004fd8d5419df889a352469`. The scoped CPU regression suite and host ASan tests passed; production HTTP lifecycle/auth and fake-backend SSE checks passed. The production real-model cancellation probe exited 0 with four `hello` responses, cancellation and subsequent serving. A separate test-only instrumented binary injected reset failure after a real streamed token; A reached FAILED and both a queued B and a later request received 503 without a session borrow. A fresh production process then served `hello`, accepted cancellation after a streamed token and served `hello` again. Raw evidence and commands are linked in `REAL_MODEL_RECOVERY_ACCEPTANCE.md` and `FAILURE_INJECTION_TESTS.md`.

Phase 5.3 overall remains PENDING: the failure-injection matrix is incomplete (including true CUDA synchronization and reference-release failure), exact decode boundaries are not instrumented, actual device allocation cleanup and exceptional shutdown remain unverified, and production CUDA sanitizer and repeated-serving acceptance are NOT RUN. No claim of recovery from a real CUDA hardware fault or production readiness is made. No unrelated process was stopped and no commit was made.

### Final-source verification

Overall Phase 5 and Phase 5.3: PENDING. The final production binary is `817ebf0605574f7c9253fe3913e3b47d8bbd4f9ece9940a1f967b107c389d516`, and the matching test-only binary is `de33b63bc6f4705320c687a217a123e7a064fa35bcba3917462cf96eb1233d9c`; source and build details are in `BINARY_PROVENANCE.md`. CPU health/scheduler, model-load failure, HTTP lifecycle, authentication and fake-backend SSE checks passed. Real-model production probes passed for four `hello` responses with cancellation/recovery, scoped TCP reset/half-close, and streamed-token cancellation followed by `hello`. Separate test-only real-model probes passed for reset failure (non-streaming HTTP 500) and reference-accounting failure (SSE error); each quarantined the session and rejected a queued request. Logs and exact commands are in `REAL_MODEL_RECOVERY_ACCEPTANCE.md` and `FAILURE_INJECTION_TESTS.md`.

Production CUDA sanitizer validation is BLOCKED: after investigating the installed library path, a minimal CUDA allocation could not be instrumented by Compute Sanitizer, although the same program ran unsanitized. See `CUDA_RESOURCE_SAFETY.md`. Actual CUDA hardware failure, allocation-level cleanup, full failure-injection matrix, verified decode kernel boundaries, active-work shutdown and repeated reliability remain PENDING or NOT RUN. No claim of production readiness is made.

Final verification: `git diff --check`, `sha256sum -c` for `phase53_source.sha256`, `phase53_tests.sha256`, and `phase53_verified_binaries.sha256` exited 0. No NeurX probe or server process remained; the pre-existing GNOME remote desktop compute process was left running. The sanitizer smoke test briefly overlapped the final decode probe; GPU snapshots from that probe are not exclusive measurements.

## Phase 5.4.1 continuation

Phase 5 and Phase 5.4.1: PENDING. The compiled-out test seam at BF16 reset synchronization produced a simulated CUDA error after real synchronization succeeded. The real gateway logged code 999, quarantined, returned cleanup failure, and rejected a queued request. This is not a hardware failure. Scoped tests, commands, hashes and limitations are in `CUDA_SYNC_FAILURE_INJECTION.md`, `PHASE5_4_REGRESSION.md`, and `PHASE5_4_GPU_VALIDATION.md`. Production binary SHA256 `f808caa20e52c9fd1f759b335565948835a9c0f73ed8853cbaa3ebb75fcf0c35`. Active-cleanup shutdown, true CUDA error destruction safety, barrier-controlled multiple-request races, recovery failure, and device sanitizers remain PENDING or NOT RUN.

## Phase 5.4.2 continuation

Phase 5 and Phase 5.4.2: PENDING. The test-only barrier exercised shutdown while cancellation cleanup was paused, and one three-request quarantine iteration passed; see `ACTIVE_CUDA_SHUTDOWN_TESTS.md` and `MULTI_REQUEST_QUARANTINE_RACE.md`. Production SHA256 `f7975df9f56335b78083887b29ea41fd2ebda061d0026e09a685e727039b061e`. The simulated error occurs after successful CUDA synchronization and does not establish safety after an actual device failure. The audit found session destructors free CUDA allocations after worker join without proof that failed synchronization drained device work, and the logical ledger does not track individual device dependencies. Safe destruction, recovery failure and device sanitizer gates remain PENDING or BLOCKED.

## Phase 5.4.3 continuation

Phase 5 and 5.4.3: PENDING. Gateway Runtime retains a non-READY model through process termination rather than invoking its CUDA-owning destructor; a test-only real-model failure probe observed retention and normal cleanup observed destruction. Production binary SHA256 `590ae94a69f73eaae2517ceccf62c225a24248dea2b8fafdb635b5c840aa215b`. This coarse safeguard does not cover allocations destroyed before Runtime teardown, initialization exceptions, allocation-level dependency tracking, or actual device error behavior; quarantine does not trigger automatic shutdown. See `DEFERRED_DESTRUCTION.md`, `SESSION_DESTRUCTOR_SAFETY.md`, and `RESOURCE_LEDGER_INTEGRATION.md`.

## Phase 5.4.4 continuation

Phase 5 and 5.4.4: PENDING. The multimodal attention position allocation is now session-owned and remains retained if CUDA completion is uncertain; a real-CUDA component injection and 11 existing attention tests passed. Production binary SHA256 `1e7ba8430c19efa3a7c9ee87065b2711f611b3a4e6a23697df944825528ed9d6`. This does not provide allocation-level ledger integration or complete temporary/initialization safety; automatic quarantine shutdown and device sanitizers remain PENDING or BLOCKED. See `TEMPORARY_BUFFER_SAFETY.md` and `ALLOCATION_LEDGER_INTEGRATION.md`.

## Phase 5.4.4 MoE continuation

Phase 5 and Phase 5.4.4: PENDING. MoE temporary workspaces are owned by the session, released after the successful path, and retained on forward exceptions; the quarantined MoE session rejects further forward/cache use. Scoped real-CUDA component, synthetic numerical, vision normal component and gateway regressions passed. Production SHA256 `da8c864d8ff1b97e8f6ad2d436bbe61de3040d1e1561ef8d9420ed74a1336933`. Vision exceptional cleanup, initialization exception safety, actual CUDA allocation ledger, automatic shutdown, genuine hardware failure and device sanitizer gates remain PENDING or BLOCKED. See `MOE_TEMPORARY_BUFFER_SAFETY.md`, `VISION_TEMPORARY_BUFFER_SAFETY.md` and `CROSS_COMPONENT_REGRESSION.md`.
