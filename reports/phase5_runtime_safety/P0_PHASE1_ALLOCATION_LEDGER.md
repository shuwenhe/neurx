# P0 Phase 1: allocation ledger integration — blocked

## Baseline

- Branch `main`, HEAD `cc3f871be29d976aa6105eb41419c9e2df1557f0`; working tree clean before this report.
- Existing production `artifact/build/serving_native/neurx_serve` SHA-256: `da8c864d8ff1b97e8f6ad2d436bbe61de3040d1e1561ef8d9420ed74a1336933`. It was not built or tested in this phase.
- Installed `/app/shuwen/s/bin/s` SHA-256: `abffb41461e9b6758ef931dde348bec82c4d8ff9b44bb810cbac34f1d83d8b5c`.
- `nvidia-smi` on 2026-12-19 showed 495 MiB allocated, including PID 2823 as C+G and four graphics processes. No CUDA workload was started.

## Path selection and call graph

Attention's multimodal position temporary is the most promising first path: `FullAttentionSession::forward` calls `Impl::alloc`, which calls `cudaMalloc`; the two multimodal RoPE kernel launches use `positions` on the default stream; `cudaDeviceSynchronize` precedes the normal `cudaFree(positions)`. Failure before verified completion sets the session to QUARANTINED and retains the session allocations at destruction. See `backend/platform/cuda/hybrid_attention_cuda.cu`. This existing device-wide synchronization is not event-level tracking and does not establish a new ledger contract.

MoE has a larger session-local allocation and workspace lifecycle in `hybrid_moe_bf16.cu`. Vision attention has simpler local `Buffer` objects, but destructors call `cudaFree` on exceptions without a ledger or explicit completion proof (`qwen35_vision_attention.cu`); it has no simpler existing S integration. Neither path was modified.

## S integration blocker

`makefile` target `build-openai-gateway` compiles and links C++/CUDA production sources and does not link an S ledger object. The separate `qwen35_vision_chat` target links `qwen35_status_control.o`, whose S `main` is exposed as `s_native_entry` and called by C++ for a stateless integer counter. That example is not an allocation, pointer, stream, event, or synchronization interface.

The existing S binding `src/device/cuda_runtime_binding.s` declares CUDA pointer interfaces but the exact installed compiler rejects it:

```text
$ /app/shuwen/s/bin/s --emit-native-object src/device/cuda_runtime_binding.s /tmp/neurx_p0_cuda_binding.o
canonical parser:3: expected identifier
exit 1
```

This failure proves only that this existing binding does not compile with this compiler invocation; it does not prove all possible S/native interoperability is impossible. The S repository's `reports/phase_4_14/FINAL_PHASE4_14_REPORT.md` records failed external pointer argument and return probes with a different isolated compiler and leaves pointer ABI support pending. It cannot establish the behavior of the current compiler. No established, verified interface currently connects S ledger state, owner/session identity, CUDA pointers, streams and events to the production release decision. Wiring a stateless integer callback alone would not satisfy those requirements. Safe integration requires establishing and testing the necessary S ABI and production call-site wiring first; no claim of fundamental impossibility is made.

## Lifecycle contract required, not implemented

```text
ALLOCATED -> ACTIVE -> COMPLETION_PENDING -> RELEASE_AUTHORIZED -> RELEASED
                  |             |
                  +----------> QUARANTINED -> RECOVERY_PENDING -> RELEASED
```

Release authorization must require verified completion of every relevant GPU dependency; uncertainty must quarantine. Owner/session validation, unique identities, duplicate and missing release detection, concurrency, and recovery remain unimplemented.

## Changes and verification

Only this report was created; no implementation source was changed, so the source diff is empty. No CPU tests for a new ledger exist or were run. No real CUDA integration, completion, fault, repeated allocation, inference, or sanitizer test was run. No stream/event dependency evidence for a new ledger exists. Prior CPU test results and Phase 5.4.4 results are historical evidence only, not validation of a new slice.

## Acceptance

| Criterion | Status | Evidence |
| --- | --- | --- |
| S ledger and state transitions | PENDING | Not implemented. |
| Actual production allocation and release authorization | PENDING | No ledger wiring; ABI integration unresolved. |
| Owner/session, duplicate and premature release checks | PENDING | Not implemented. |
| Verified CUDA completion and quarantine | PENDING | No new ledger or CUDA test. |
| Existing inference preserved | PENDING | Production binary unchanged; no inference regression run. |
| Reproducible CPU and real CUDA tests | PENDING | No new implementation to test; GPU occupied. |

Remaining risks include pointer and CUDA ABI correctness, stream dependency coverage, allocation registration failure cleanup, concurrent access, ownership propagation, and retaining quarantined resources until completion is established. The compiler limitation is an integration blocker, not a proof that an S-only solution cannot be engineered.
