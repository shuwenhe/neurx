# NeurX Phase 3 acceptance — interim evidence

**Overall PENDING; production readiness is not established.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. This report is an interim result: the requested deterministic HTTP/SSE and GPU races, full regression suite, and two-session isolation have not been completed. The directory name is a requested label; execution occurred 2026-12-17 Asia/Shanghai. No production source was modified. The pre-existing modified Task 3.1 runner and prior untracked reports were preserved.

## ASan/CUDA — BLOCKED

Run `python3 reports/v1_acceptance_20261219_phase3/run_cuda_controls.py` from repository root. `00_environment.json` records versions, selected environment and GPU state; `01_cuda_asan_minimal_reproduction.json` contains commands, flags, linkage, durations and raw results. Normal and GCC UBSan-only calls to `cudaGetDevice` succeeded; GCC ASan and Clang 18 ASan each returned CUDA error 2 and exit 1. This is a reproducible ASan/CUDA initialization interaction, not an established internal root cause. Phase 2 also tested static versus shared cudart and measured low process RSS with substantial GPU free memory. No evidence proves which driver/runtime interaction or mapping causes the failure.

`docker run --rm --gpus all --entrypoint /bin/sh neurx-inference:latest -c 'nvidia-smi -L; cat /etc/os-release | head -2'` failed: Docker could not discover a GPU vendor from CDI. No alternate GPU host was available. A candidate environment needs NVIDIA GPU passthrough, a mutually compatible NVIDIA driver/CUDA runtime and an ASan-capable host compiler, and must first pass these same minimal controls before real-model ASan is attempted. No particular version combination is proven compatible here. Do not suppress sanitizer checks.

## Host and device sanitizers

`02_host_asan_ubsan.json`, reproducible with `python3 reports/v1_acceptance_20261219_phase3/run_host_controls.py`, records PASS for the existing ASan registry harness, ordered finalization harness, and ASan+UBSan scheduler harness. Each covers 100 iterations of its reported scenarios; these are in-process host tests and do not prove HTTP, streaming, actual model lifecycle, or all ownership transitions. See Phase 2 `06_cancellation_completion_races.json` for the precise scenario boundaries.

This phase’s real-model racecheck is a scoped PASS: one inference returned 5, one cancellation returned 202 followed by 409, the process exited 0, and the log reports zero hazards. See `compute_real_racecheck.json` and `compute_real_racecheck.log`; the reused runner leaves its JSON status field PENDING, so the classification here is based on the recorded responses, exit code and tool summary. Cancellation was submitted with an active request but is not a controlled GPU-kernel race.

Phase 2 real-model memcheck, initcheck, racecheck and synccheck were scoped PASS, with full memcheck leak checking reporting zero leaked CUDA bytes in the exercised path; see `../v1_acceptance_20261218_runtime_safety/02_compute_sanitizer_results.json` and individual logs. Device sanitizer coverage is separate from host ASan and does not establish every kernel or interleaving.

## Two-session admission and isolation — BLOCKED

The only GPU is an RTX 4060 Ti with 16,380 MiB total and shared desktop usage (`00_environment.json`). The earlier actual measurement, `../v1_acceptance_20261218_runtime_safety/two_session_marked_result.json`, found session A accounted for 11,931,400,992 bytes with context 128, chunk 32, 12 GiB budget and 512 MiB headroom; B failed GPU admission and global use peaked at a sampled 15,323 MiB. Two times the measured allocation alone is approximately 22.22 GiB, excluding driver, concurrent desktop usage, transient peaks and headroom. A 32 GiB or larger GPU is a practical next test target, not a proven sufficient requirement; verify actual free memory and admission on that machine. Context 128 was already used in the failed admission probe, unlike gateway context 2048. Per-category weight, recurrent, workspace, and transient peak accounting remains incomplete; do not extrapolate from budgets alone.

The available Qwen2.5-0.5B checkpoint declares `Qwen2ForCausalLM`, while `src/runtime/model/architecture_registry.cpp` accepts `Qwen3_5MoeForConditionalGeneration`; it is not a validated substitute. No smaller compatible checkpoint or validated shared-session architecture was identified. Two independent model sessions, session reset isolation, and cross-tenant leakage therefore remain untested. Four concurrent requests sharing one session do not establish them.

## HTTP, SSE and GPU races — PENDING

No new controlled HTTP/SSE barriers were implemented in this phase. The previous host-controlled and probabilistic races cannot prove cancellation during terminal transition, prefill/decode, final token or DONE delivery, disconnect, active worker shutdown, or GPU allocation/release at those precise points. Those scenarios, 100 repetitions where practical, event ordering, registry cleanup and worker/GPU ownership remain mandatory. There is no new end-to-end GPU lifecycle race evidence.

## KV-cache lifecycle — PENDING

Phase 2 test-only counters measured 20 full-attention K/V buffers, 83,886,080 bytes retained for reuse and released on clean shutdown, with zero tracked free failures. Normal completion retained logical length 26 until reset; tested active cancellation and disconnect reset length to zero. See `../v1_acceptance_20261218_runtime_safety/04_kv_cache_lifecycle.json`. `FullAttentionSession::reset` synchronizes and resets logical length; it does not erase the backing K/V data or release capacity. The BF16 and float DeltaNet reset implementations explicitly zero recurrent state/history when no replacement state is supplied and synchronize; source inspection is not a physical-erasure test and does not account for other allocations. Allocated capacity, active request ownership, total reserved device memory and physical release are different quantities; only the scoped K/V buffers were directly instrumented.

## Regression — PENDING

The host controls were rerun in this phase. Phase 2 scoped evidence covers the 100 sequential real-model requests, ten clients, queue full/timeout, cancellations, disconnect, tenant isolation and SDK streaming/non-streaming; see `../v1_acceptance_20261218_runtime_safety/07_regression_results.json` and `queue_regression/`. These are previous results, not a fresh complete Phase 3 regression. No production changes were made in this phase. Fresh full regression is still required.

## Next priority

Add test-only bounded barriers at registry terminal transition, queue acquisition, stream final-token/DONE delivery and shutdown, with per-request state/worker/KV counters; exercise controlled HTTP/SSE interleavings and GPU cleanup without production delays. In parallel, obtain a GPU-passthrough ASan-compatible environment and a larger GPU or verified compatible smaller model. Re-run the full real-model regression after changes and maintain PENDING until all mandatory criteria are demonstrated.
