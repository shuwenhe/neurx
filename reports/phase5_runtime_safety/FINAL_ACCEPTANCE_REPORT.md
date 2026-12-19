# Runtime safety acceptance — 2026-12-19

**Overall: BLOCKED. Production readiness is not established.** This is a partial assessment, not completion of the requested milestone. No production source or binary was changed during this assessment. In particular, no authoritative CUDA allocation ledger was integrated and the full fault and shutdown matrix was not implemented or run. No actual CUDA hardware fault was induced or observed.

## Baseline and provenance

- Git HEAD: `cc3f871be29d976aa6105eb41419c9e2df1557f0` (`fix:neurx`). Before this work, three reports were untracked: `P0_PHASE0_5_1_S_NATIVE_ABI.md`, `P0_PHASE0_5_2_NATIVE_IMPORT_POINTER_ABI.md`, and `P0_PHASE1_ALLOCATION_LEDGER.md`; they were preserved. No new commit was created.
- Existing production executable `artifact/build/serving_native/neurx_serve`: SHA-256 `da8c864d8ff1b97e8f6ad2d436bbe61de3040d1e1561ef8d9420ed74a1336933`. Existing test-only executable `artifact/build/serving_native/neurx_serve_phase53_injection`: `856cee2d57610720cdd44611ca5e9feba673a3cbdf686ec1e8acc0cc37901431`. Existing fake backend: `f847e35da9529689afcad07f4ea6663ca2da31f19a0ac219f08b6061817233c1`. The executables were not rebuilt; correspondence of their bytes to this Git HEAD has not been independently established. Host test executables were separately compiled from current source.
- GPU: RTX 4060 Ti, 16,380 MiB, driver 580.196.07. Initial usage was 502 MiB with no unverified compute workload; the 122 MiB compute-and-graphics process was verified as the user-owned GNOME remote desktop daemon. Desktop processes were left alone. The probes checked free memory and existing compute processes before starting. Each GPU probe recorded 502 MiB before and after; these snapshots are not allocation-level leak proof or peak measurements.
- Relevant production components: `src/serving/native/openai_gateway.cpp`, `request_scheduler.h`, `hf_cuda_backend.cu`, the Qwen session and CUDA implementations under `backend/platform/cuda/`, including `hybrid_deltanet_bf16.cu`, `hybrid_attention_cuda.cu`, `hybrid_moe_bf16.cu` and `qwen35_vision_attention.cu`. The `ResourceLedger` in `src/serving/native/resource_ledger.h` records request-scoped logical resources; the gateway uses it for borrowed model-session references, not an inventory of CUDA allocations or completion dependencies.
- Prior Phase 4 and 5 reports were inspected, including `reports/v1_acceptance_20261220_phase4_13/FINAL_PHASE4_13_REPORT.md`, `FINAL_PHASE5_REPORT.md`, `ALLOCATION_LEDGER_INTEGRATION.md`, and `INITIALIZATION_EXCEPTION_SAFETY.md`. Historical results are not new acceptance evidence.

## Evidence collected in this assessment

Raw logs and scripts are in `acceptance_20261219/`:

- Seven existing host tests (request lifecycle, logical resource ledger, scheduler, session health, scheduler health, scheduler shutdown and isolation) passed. A host-only ASan scheduler-shutdown test passed. The saved `run_host_checks.sh` was rerun successfully. These do not verify CUDA allocation ownership or GPU memory safety.
- Existing model-free HTTP lifecycle and authentication smoke tests passed (`http.log`, `auth.log`).
- The unchanged production binary passed `phase52_model_cancellation.py`: four real Qwen3.6 responses, cancellation returning 409, then successful queued and subsequent requests (`model-probe.log`, `model-server.log`). It does not establish precisely controlled prefill and decode cancellation boundaries.
- The separate test-only binary passed `phase541_sync_failure.py`: a simulated error during cancellation caused a FAILED request, 500 cleanup error, QUARANTINED state, rejection of a queued request with 503, and retention of the model until process teardown (`sync-probe.log`, `sync-server.log`). The seam in `hybrid_deltanet_bf16.cu` substitutes `cudaErrorUnknown` **after successful `cudaDeviceSynchronize`**. This is a simulated error, not evidence of a hardware fault or of safe behavior with genuinely uncertain completion. It does not prove all new requests are rejected under every race.
- Following the injected run, a fresh production process loaded the real model and returned HTTP 200 with `hello` (`recovery-probe.log`, `recovery-server.log`). This is one fresh-process recovery, not repeated recovery or in-process recovery.
- Compute Sanitizer startup with `/bin/true` exited 13 due to missing `libsanitizer-collection.so`; specifying the documented injection path exited 255 before an instrumented API call (`compute-sanitizer-smoke.log`, `compute-sanitizer-injection-path.log`). This is not a device sanitizer pass. The prior report documents a minimal CUDA allocation probe failing under the tool; actual inference was not instrumented in this assessment.

`run_host_checks.sh` reproduces the host checks. `run_gpu_probes.sh` gives the sequential commands used for the three scoped real-model probes; it has not itself been run end-to-end. These scripts do not implement full acceptance. Existing GPU probes perform their own admission checks, and must not be run alongside other GPU workloads. Binary checksums are in `binaries.sha256`.

## Acceptance criteria

| Criterion | Status | Evidence and remaining gap |
| --- | --- | --- |
| 1. All production resource ownership invariants pass | BLOCKED | Actual CUDA allocations and dependencies are not covered by the logical ledger; initialization and exceptional vision cleanup remain unproven. |
| 2. CUDA failure reliably triggers quarantine | BLOCKED | One simulated post-success synchronization error passed; genuine failure and all production completion boundaries are untested. |
| 3. No quarantined session accepts new requests | BLOCKED | One queued request was rejected in the scoped simulation; all races and admission paths are not proven. |
| 4. Shutdown never frees resources with uncertain CUDA completion | BLOCKED | Retention was observed on the simulated path; other allocations, initialization failures and genuine uncertain completion remain unverified. |
| 5. No double-free, use-after-free or ownership violation | BLOCKED | Host-only tests passed; no complete allocation ledger, production device sanitizer run or exhaustive lifecycle test exists. |
| 6. Fresh-session recovery succeeds | BLOCKED | One fresh process succeeded after simulated failure; repeated recovery and actual hardware failure were not tested. |
| 7. Existing real-model inference continues to work | BLOCKED | Scoped Qwen3.6 inference passed; the full existing inference regression suite and rebuilt source/binary correspondence remain unverified. |
| 8. All results reproducible and tied to exact production binary | BLOCKED | Existing executables were hashed, and scoped scripts and logs retained; binary-to-HEAD build provenance and complete acceptance reproduction are missing. |

## Required remaining work

Implement and validate a fail-closed allocation ledger covering every production CUDA allocation, ownership transfer, registration failure, completion dependency, release and shutdown path. Close exceptional initialization and temporary-buffer cleanup gaps. Add production-boundary injection and deterministic tests for prefill/decode cancellation, CUDA failure during cancellation, release failure, active gateway shutdown, queued scheduler shutdown and concurrent cancellation/session shutdown. Run the full regressions, repeated fresh-process recovery, allocation-level leak checks, compatible host sanitizers and working device sanitizers. Build the exact source into isolated production and test-only binaries, capture build commands, source state and hashes, and rerun the complete suite against those artifacts. Until then, all eight criteria remain blocked.
