# P0 CUDA lifecycle baseline — 2026-12-22

**Production acceptance: BLOCKED.** This is a fresh baseline and bounded regression check, not completion of the requested implementation. No production source was modified, no isolated production gateway was built, and no production binary was replaced during this investigation. The comprehensive migration, validation and acceptance criteria remain outstanding.

## Baseline

- Local HEAD: `9aaa4a3ca4f02744c2bfee441101b5a564b7b1c2`, branch `main`. The checkout has pre-existing tracked and untracked changes; see `p0_baseline_20261222/status.txt` and `tracked.diff`. The status predates this report and evidence directory. Untracked contents are not included in the tracked diff, and their complete hashes were not captured.
- Installed gateway SHA-256: `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`. Its correspondence to current sources is unproven. Selected hashes are in `p0_baseline_20261222/selected.sha256`; they are not a complete source manifest.
- The dry-run of `make -n build-openai-gateway` is in `p0_baseline_20261222/production-build-dry-run.log`; it is not a build log. The gateway build includes the hybrid attention, DeltaNet, MoE, decoder and vision CUDA units. See `makefile` around lines 1575–1588 and 2860–2878.
- RTX 4060 Ti, driver 580.196.07, nvcc 12.0.140. The captured GPU snapshot shows desktop processes; no inference workload was launched in this investigation. See `gpu.txt` and `nvcc.txt` in the evidence directory.

## Source findings

The existing detailed source inventory is `PHASE5_13_ALLOCATION_LIFECYCLE_AUDIT.md`; previous Phase 5.7–5.12 reports contain earlier scoped evidence. The production ledger-backed mRoPE temporary is not a whole-model ownership system. Direct allocation and destructor-time release persist, for example, in `backend/platform/cuda/hybrid_attention_cuda.cu`, `hybrid_deltanet_bf16.cu`, `hybrid_moe_bf16.cu`, `hybrid_moe_layer.cu`, `qwen35_model_session.cu`, and vision operator files. Raw pointers cross CUDA launch and copy boundaries, and existing scoped callbacks cannot prevent pointer escape or omitted operands. No claim of complete runtime allocation enumeration or opaque library allocation coverage is made.

The pre-existing Phase 5.12 constructor retention fix is narrower than authoritative registration and does not settle all initialization or host staging failure paths. Cancellation does not establish GPU completion. The audit records that shutdown and session retention do not reconcile all allocations or leases. These gaps block every requested production-wide lifecycle claim until the paths are migrated and verified.

## Fresh checks

| Check | Result | Evidence |
| --- | --- | --- |
| `bash tests/inference_server/next_mission_legacy_guard.sh` | PASS, scoped interface checks | `p0_baseline_20261222/legacy.log` |
| `g++ -std=c++17 -g -pthread tests/inference_server/phase510_lease_race_test.cpp -o /tmp/neurx-p0-20261222/host-race` followed by that binary | PASS, 1,000 host acquire/release races | `p0_baseline_20261222/host-race.log`; binary hash in `selected.sha256` |
| `timeout 30 compute-sanitizer --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 reports/phase5_runtime_safety/phase512.kATmqkqs/sanitizer-probe/probe` | BLOCKED, exit 255 before first instrumented API call | `p0_baseline_20261222/sanitizer.log` |
| ASan, TSan, real text and multimodal inference, HTTP/SSE, cancellation, failure injection, shutdown and fresh-process recovery | NOT TESTED in this investigation | Historical results in earlier reports are not fresh acceptance of a new binary. |
| Isolated production build and complete source/binary provenance | NOT TESTED | Dry run only; selected hashes are incomplete. |

No deterministic failure injection or real CUDA event lifecycle test was run in this investigation. The sanitizer failure is a tool startup failure, not evidence of a hardware fault. All mandatory acceptance criteria remain unverified or blocked; successful scoped host checks do not establish production safety.
