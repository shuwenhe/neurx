# Initial audit

Status: PENDING. Audit performed 2026-12-18 Asia/Shanghai; source review is not an exhaustive CUDA allocation audit.

Repository `/app/shuwen/neurx`: branch `main`, HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; `git status --short` was empty. Branches: local `main`, `origin/main` (origin HEAD points to main). Last five commits: fb87d220, d1a7f0b5, a4a39c3e, e80a74b8, 1fa67802. Phase 4.2–4.14 evidence resides under `reports/v1_acceptance_20261220_phase4_*`; existing Phase 5 scripts and `artifact/acceptance/phase5_6` concern other acceptance work. Phase 4.9 explicitly labels its event bridge diagnostic, and Phase 4.14 reports gateway integration PENDING. Preserve their evidence.

GPU snapshot: RTX 4060 Ti, 1271 MiB used of 16380 MiB, 22% utilization; listed GPU processes were desktop/display applications, with no NeurX inference process observed. No reusable model session was observed. This is a point-in-time observation, not a reservation. No GPU experiment was launched. CUDA compiler and compute-sanitizer are present. Model directory `/app/shuwen/model/Qwen3.6-35B-A3B` exists; model viability was not verified.

## Execution path and gaps

`make build-openai-gateway` builds `src/serving/native/openai_gateway.cpp`, `serving_socket.c`, model/tokenizer code and CUDA Qwen sources into `artifact/build/serving_native/neurx_serve`. HTTP handler authenticates, registers a `RequestContext` by owner and optional request ID, enters `RequestScheduler::acquire`, and on admission uses a single shared `Qwen35ModelSession` protected by `model_mutex`; prefill/decode use the CUDA model stack. Socket error polling or explicit cancellation is checked while queued and at boundaries around inference; cancellation resets the shared model from the worker. Scheduler shutdown stops admission and workers are joined before runtime destruction.

The production registry has a terminal boolean, not the specified state machine, and requests without an explicit ID are not registered. The scheduler is serial and has no ownership-aware release check. Disconnect polling does not itself constitute evidence of GPU cancellation or correct resource release. The one session and shared cache cannot establish two genuine independent sessions. CUDA buffers are allocated as model/session resources; the requested per-request ledger and synchronization proof are absent. Model `run` ends in a device-to-host `cudaMemcpy` on the successful path, but exceptional paths and all dependent CUDA operations require further audit. `/metrics` exists but lacks several requested names, types and measurements. No Phase 4 diagnostic ledger is integrated in this production path.

Source SHA-256 at audit:

- `src/serving/native/openai_gateway.cpp`: `7035a6550afe974c6958d8c73a8e464ef0a2ff798e1d6b7980e4d10ad8998f0b`
- `src/serving/native/request_scheduler.h`: `1188f06240f9400ec952958b519b9e7e44094770379637564f70a87a3baa50bb`
- `src/serving/native/serving_socket.c`: `56729578dc68b1f1914f7583e677f4f1066962b38a41aea0f00b00ffc33026ac`
- `backend/platform/cuda/qwen35_model_session.cu`: `7f0ef98a910a07d6801d9bf96993470de324638f0673b3bbd3bdf21ebbe4c969`
- `backend/platform/cuda/hybrid_complete_stack.cu`: `287971347b31f36559cd43c9403f994587310d57970948d9ceb5156da784f393`

## Phase 5.1 verification

At the start of this follow-up the HEAD and branch were unchanged; the prior report directory was untracked and preserved. The initial production-path description remained accurate. GPU snapshot at 09:24 Asia/Shanghai: 1317/16380 MiB used, 22% utilization, with desktop processes and no observed NeurX model process. This observation is not a GPU reservation.
