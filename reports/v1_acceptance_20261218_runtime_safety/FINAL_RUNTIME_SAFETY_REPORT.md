# NeurX runtime safety acceptance — final evidence review

**Overall: PENDING. No production-readiness claim.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. The production gateway was not modified; diagnostics were built from copies in this directory. The existing modified Task 3.1 runner and prior untracked evidence were preserved. The requested report directory's `20261218` name is a label; execution began on 2026-12-17 in Asia/Shanghai. Environment and serving-binary SHA-256 are in `00_environment.json`.

## Findings so far

- **Registry — scoped PASS:** `03_registry_cleanup.json` records normal completion, queued cancellation, active cancellation, disconnect, and 100 real sequential requests. Each of the 100 returned the expected answer and ended with zero test-observed registered IDs, owner entries, active requests and queue depth. Two queued/active requests were observed as one registration per owner. Requests without an explicit ID are intentionally not in this registry. This does not count all worker threads.
- **Full-attention KV — scoped PASS; overall PENDING:** `04_kv_cache_lifecycle.json` and `03_registry_cleanup_kv_release.json` record 20 full-attention key/value allocations, 83,886,080 bytes, stable through requests and three resets, and zero tracked buffers/bytes/free failures at clean process shutdown. Normal completion left logical session length 26 until the next reset; active cancellation and disconnect reset it to zero. Storage belongs to the model session and is retained for reuse. This does not measure physical data erasure, DeltaNet state, every CUDA allocation, or every cancellation point.
- **Two model sessions — BLOCKED:** `two_session_marked_result.json` records session A constructed with 11,931,400,992 model-allocated bytes; B failed GPU memory admission, with sampled global GPU use reaching 15,323 MiB on a 16,380 MiB GPU. The first existing 6 GiB-per-session probe failed even earlier on expert-cache admission. No two-session isolation claim is possible.
- **Tenant — scoped PASS; overall PENDING:** `05_concurrent_tenant_isolation.json` records four correct distinct outputs across two keys, including reuse of request IDs across owners, denied cross-tenant cancellation, and successful owner cancellations. Own and cross-tenant request-inspection GET both returned 404 because the gateway has no inspection route. No persistent HTTP session/reset API was found; concurrent persistent-session isolation remains unproven.
- **Races — scoped PASS; overall PENDING:** `06_cancellation_completion_races.json` records 100 ordered cancellation-before-completion, 100 terminal-before-unregistration and after-cleanup checks, 100 simultaneous completion/cancellation, 100 double-cancellation, 100 owner-isolation and 100 queue/shutdown trials. Controlled scheduler tests under ASan+UBSan exercise 100 cancellations before dequeue and 100 after acquisition. These are host-level tests; no deterministic HTTP/SSE or CUDA finalization/worker-shutdown race is proved.
- **ASan — BLOCKED:** `01_asan_ubsan_results.json` and related controls show the real-model server returns CUDA error 2 during `cudaGetDevice`, before GPU model-weight allocation. Minimal CUDA initialization succeeds normally but fails with the same error under GCC ASan, combined ASan+UBSan, shared CUDA runtime, and Clang 18 ASan+UBSan. Sampled host RSS was under 400 MiB and global GPU free memory above 14 GiB in the reproduction. Exact lower-level mechanism is unknown; virtual ASan shadow reservation is not resident RAM. Do not infer a conventional exhausted-GPU-memory cause. Host scheduler and registry race tests passed under sanitizers, and prior UBSan real inference passed for one request.
- **Compute Sanitizer — scoped PASS; full coverage PENDING:** the toolkit injection directory lacked `TreeLauncherSubreaper`; the same installed package provided it in `/usr/bin`. A temporary symlink-only layout fixed startup without changing system files. The minimal allocation/kernel/copy/free probe passed memcheck, initcheck, racecheck and synccheck. Real-model memcheck passed one correct inference and one cancellation submitted while the active-request metric was one, and separate `--leak-check full` reported zero errors and zero leaked bytes on clean shutdown. See `02_compute_sanitizer_results.json` and `compute_real_memcheck*.json`. Real-model initcheck, racecheck and synccheck also passed one correct inference and one cancellation each with clean exit and zero reported errors/hazards. The cancellation was submitted after the active-request metric became one; this does not prove a GPU kernel was already running in every mode. No kernel filters or launch limits were set, but the tool did not emit an exhaustive kernel-name inventory. These passes cover only the exercised paths; see the individual `compute_real_*.json` and logs.
- **Regression — scoped PASS:** `07_regression_results.json`, `scheduler_regression.json`, and `queue_regression/` cover real-model sequential, ten clients, queue full/timeout, active and streaming cancellation, client disconnect, cross-tenant cancellation, SDK streaming/non-streaming, and the existing scheduler test. Test coverage does not prove all races.

## Reproduction

All commands are run from `/app/shuwen/neurx`. Copy the test sources into a **new** empty report directory before rerunning: runners use exclusive output files and fixed relative report paths. The binaries and temporary symlink layout are under `/tmp`; no keys are written to evidence. Core commands:

```bash
nvcc -O0 -lineinfo reports/v1_acceptance_20261218_runtime_safety/cuda_probe.cu -o /tmp/neurx-runtime-safety-cuda-probe-o0
compute-sanitizer --tool memcheck --target-processes all --injection-path /tmp/neurx-runtime-safety-sanitizer --error-exitcode 99 /tmp/neurx-runtime-safety-cuda-probe-o0
python3 -u reports/v1_acceptance_20261218_runtime_safety/asan_memory_probe.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/tenant_isolation.py
bash reports/v1_acceptance_20261218_runtime_safety/build_diagnostic.sh
python3 -u reports/v1_acceptance_20261218_runtime_safety/lifecycle_probe.py
bash reports/v1_acceptance_20261218_runtime_safety/build_diagnostic_kv_release.sh
python3 -u reports/v1_acceptance_20261218_runtime_safety/kv_release_probe.py
bash reports/v1_acceptance_20261218_runtime_safety/build_races_finalization.sh
/tmp/neurx-runtime-safety-races-finalization/neurx_serve
python3 -u reports/v1_acceptance_20261218_runtime_safety/queue_regression/run_queue_isolation.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/run_two_session_marked.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/run_compute_real.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/run_compute_real_memcheck_leak.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/run_compute_real_initcheck.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/run_compute_real_racecheck.py
python3 -u reports/v1_acceptance_20261218_runtime_safety/run_compute_real_synccheck.py
```

Exact instrumented commands, response bodies, durations, and raw logs are in the named JSON evidence and scripts. Recreate the temporary sanitizer layout by linking the installed `/usr/lib/nvidia-cuda-toolkit/compute-sanitizer/*.so`, `/usr/bin/TreeLauncherSubreaper`, and `/usr/bin/TreeLauncherTargetLdPreloadHelper` into a new temporary directory.

## Remaining blockers and next priority

1. **ASan real-model inference remains BLOCKED:** in this environment `cudaGetDevice` itself returns CUDA error 2 under both GCC and Clang ASan controls. Diagnose the CUDA/toolchain/driver or address-space interaction on a compatible environment; do not disable sanitizer checks to declare a pass. `01_cuda_initialization_controls.json`, `01_asan_memory_reproduction.json`, and `asan_gdb_detail.log` contain the controls and trace. The C++ backtrace was collected under ptrace solely to locate the failure; LeakSanitizer itself does not work under ptrace.
2. **Multi-session isolation remains BLOCKED** by GPU memory admission and the gateway does not expose persistent HTTP session IDs. Use a larger GPU or a validated smaller compatible checkpoint/configuration; re-run `run_two_session_marked.py`, then exercise cross-tenant session/reset isolation. A 404 from the absent inspection route is not a test of fine-grained authorization.
3. **Lifecycle acceptance remains PENDING:** normal completion retains logical session length and GPU KV storage until reset or shutdown. The existing serial gateway resets before the next request, and tested cancellation resets to zero, but physical erasure, DeltaNet/recurrent-state accounting, all request-to-cache ownership and all cancellation safe points were not established. Under memcheck, cancellation was accepted and completed roughly 128 seconds later; this is instrumented latency, not a production latency estimate.
4. **Race acceptance remains PENDING:** the host tests are useful but do not control the mutex-protected transition inside production HTTP/SSE handling, prove GPU release in every interleaving, or exercise active worker shutdown. Add bounded test-only synchronization hooks and run controlled HTTP/SSE and GPU races, including cancellation/dequeue and shutdown.
5. **Coverage limits:** real-model Compute Sanitizer tests used one short inference and one active cancellation per mode, no explicit kernel filter or launch limit. The tool did not emit kernel names, so the exact executed-kernel inventory remains unverified. The minimal probe's single kernel was `fill`. Full leak checking reported zero leaked CUDA bytes at shutdown for its tested path only.

Prioritize a compatible ASan-capable CUDA environment and hardware sufficient for two model sessions, while adding narrowly scoped lifecycle and deterministic race observability. Overall acceptance remains **PENDING** until those gaps are reviewed.
