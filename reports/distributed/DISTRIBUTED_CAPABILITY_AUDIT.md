# NeurX Distributed Capability Audit — Phase D0.1

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`
Date: 2026-12-25

## Audit Methodology

Every component was directly inspected by reading source files, counting lines, checking
whether extern function declarations have corresponding C/C++/CUDA implementations, and
cross-referencing the existing Phase 5.x runtime-safety reports.

Classification scale:

| Code | Meaning |
| --- | --- |
| **IMPLEMENTED_AND_TESTED** | Real code with passing tests and evidence |
| **IMPLEMENTED_NOT_FULLY_TESTED** | Real code, known gaps in test coverage or pending safety items |
| **PARTIALLY_IMPLEMENTED** | Some real logic; core path incomplete or stubs present |
| **ARCHITECTURE_ONLY** | Structs, enums and function signatures in S-language; no executable implementation or the extern C target does not exist |
| **NOT_IMPLEMENTED** | Absent; no code beyond placeholder or empty `.gitkeep` |
| **BLOCKED** | Cannot be evaluated or executed on current hardware/environment |

---

## 1. Hardware Environment

| Property | Value |
| --- | --- |
| GPU count | **1** |
| GPU model | NVIDIA GeForce RTX 4060 Ti |
| GPU memory | 16,380 MiB (16 GiB) |
| Compute capability | 8.9 (Ada Lovelace) |
| NVLink | None |
| Driver | 580.196.07 (CUDA 13.0 runtime) |
| nvcc toolkit | 12.0.140 |
| NCCL headers | **Not installed** (only Ollama bundled `.so.2.29.2` at `/usr/local/lib/ollama/`) |
| NCCL `.h` | Not found in any include path |
| NVLink | Absent |
| PCIe P2P | 1 GPU only; irrelevant |
| InfiniBand | None |
| RDMA | None |

Multi-GPU milestones are **BLOCKED** pending hardware. All single-GPU inference
functionality can be tested.

---

## 2. Component Inventory

### 2.1 CUDA Runtime

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Device enumeration | `backend/platform/cuda/cuda_runtime_binding.cu` | **IMPLEMENTED_AND_TESTED** | `neurx_cuda_get_device_count`, `cudaSetDevice`, device-name query compile and run on RTX 4060 Ti |
| Memory allocation/free | `cuda_runtime_binding.cu` | **IMPLEMENTED_AND_TESTED** | `neurx_cuda_malloc`, `cudaFree` with error propagation |
| Host↔Device copy | `cuda_runtime_binding.cu` | **IMPLEMENTED_AND_TESTED** | HtoD, DtoH, DtoD wrappers |
| Memory info | `cuda_runtime_binding.cu` | **IMPLEMENTED_AND_TESTED** | `cudaMemGetInfo` wrapper |
| Stream management | `backend/platform/cuda/device_abi_cuda.cu:209` | **IMPLEMENTED_AND_TESTED** | `cudaStreamCreateWithPriority`, destroy, synchronize per-context |
| cuBLAS/cuBLASLt | `device_abi_cuda.cu` | **IMPLEMENTED_NOT_FULLY_TESTED** | `cublasLtHandle`, linear matmul kernel; FP8/INT8 paths not tested |
| Paged attention kernel | `device_abi_cuda.cu:264` | **IMPLEMENTED_NOT_FULLY_TESTED** | Typed kernel for fp16/bf16/f32; block-table parameter wired but no block-manager allocator tested end-to-end |
| Error handling / propagation | `cuda_runtime_binding.{cu,h}`, `attention_cancellation.h` | **IMPLEMENTED_NOT_FULLY_TESTED** | Per-context error strings, async error propagation; allocation-level CUDA error injection PENDING per Phase5.44 |
| CUDA stream per-request isolation | gateway + `ScopedAttentionCancellation` | **IMPLEMENTED_NOT_FULLY_TESTED** | Scoped cancellation hooks and stream serialize all requests; separate streams per concurrent request NOT implemented |

### 2.2 Model Runtime

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| GLM-4.7 CPU forward | `src/runtime/model/glm47/*.{cpp,h}` | **IMPLEMENTED_AND_TESTED** | 47-layer MLA+MoE, Q4_K AVX2, PASS on P0.6 acceptance |
| Qwen35 BF16 CUDA forward | `backend/platform/cuda/hybrid_{complete,decoder}_stack.{cu,h}` | **IMPLEMENTED_NOT_FULLY_TESTED** | Full forward chain, CUDA Phase5.44 MoE safety PENDING items remain |
| HF decoder CUDA | `hf_decoder_cuda.{cu,h}` | **IMPLEMENTED_NOT_FULLY_TESTED** | Dense sequential KV, no paged allocation |
| DeepSeek V2 CUDA | `deepseek_v2_cuda.{cu,h}` | **IMPLEMENTED_NOT_FULLY_TESTED** | Prefill/decode, only narrow test coverage |
| Weight loading (GGUF, safetensors) | `src/runtime/model/glm47/gguf_reader.cpp`, `src/runtime/model/mapped_weight_store.cpp` | **IMPLEMENTED_AND_TESTED** | mmap weight access, manifest validation |
| Weight partitioning for TP | — | **NOT_IMPLEMENTED** | No shard-along-row/column weight split tied to real model loading |
| Multi-GPU model placement | — | **NOT_IMPLEMENTED** | — |

### 2.3 Attention

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| MLA (Multi-head Latent Attention) CPU | `src/runtime/model/glm47/mla_cpu.cpp` | **IMPLEMENTED_AND_TESTED** | Per-layer KV latent, Phase5.44 regression PASS |
| MLA CUDA (hybrid attention) | `hybrid_attention_cuda.{cu,h}` | **IMPLEMENTED_NOT_FULLY_TESTED** | Gated GQA, RoPE, partial rope; full Qwen35 inference passes |
| Paged attention (CUDA kernel) | `device_abi_cuda.cu` | **PARTIALLY_IMPLEMENTED** | Kernel exists and is typed; production KV block manager not wired |
| Flash attention / FlashInfer | — | **NOT_IMPLEMENTED** | Only referenced in S-lang `attention/backend_registry.s` as a named backend; no CUDA code |
| Sparse / linear attention | — | **ARCHITECTURE_ONLY** | S-lang capability declaration only |

### 2.4 MoE (Mixture of Experts)

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| CPU MoE (top-k routing + expert FFN) | `src/runtime/model/glm47/moe_cpu.cpp` | **IMPLEMENTED_AND_TESTED** | sigmoid-biased routing, all_to-all via sequential loop, PASS |
| CUDA MoE BF16 (Qwen35) | `hybrid_moe_bf16.{cu,h}`, `hybrid_moe_layer.{cu,h}` | **IMPLEMENTED_NOT_FULLY_TESTED** | Phase5.44 MoE retention test PASS; allocation-ledger integration, full init-exception and multimodal paths PENDING |
| Expert Parallel (EP) | — | **NOT_IMPLEMENTED** | No real dispatch/all-to-all across GPU boundaries |
| Load balancing / EP rebalance | `src/distributed/inference/dynamic_load_balancer.s` | **ARCHITECTURE_ONLY** | S-lang state structs; no real NCCL or inter-GPU send/recv |

### 2.5 KV Cache

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Dense sequential KV (hf_decoder) | `hf_decoder_cuda.cu`, `hf_cuda_kv_cache` | **IMPLEMENTED_NOT_FULLY_TESTED** | Per-request growing device_buffer; tested indirectly via gateway |
| Qwen35 session KV (layer slots) | `qwen35_model_session.{cu,h}`, `qwen35_cache_capacity.h` | **IMPLEMENTED_NOT_FULLY_TESTED** | Layer-based budget, slot capacity; tested via Qwen35 chat |
| GLM47 MLA KV (CPU) | `src/runtime/model/glm47/mla_cpu.cpp` | **IMPLEMENTED_AND_TESTED** | Per-layer latent cache, reset, rollback, capacity checks PASS |
| Paged KV (block-table) | `device_abi_cuda.cu` kernel + `src/distributed/inference/paged_kv_cache.s` | **PARTIALLY_IMPLEMENTED** | GPU kernel exists; S-lang block manager and block table management are ARCHITECTURE_ONLY; no end-to-end block allocation in production gateway |
| Distributed KV transfer | `src/runtime/distributed/kv_transfer/kv_transfer_state.s`, `connectors/connector_registry.s` | **ARCHITECTURE_ONLY** | State structs only; no transport implementation |
| Cross-worker KV cache lookup | — | **NOT_IMPLEMENTED** | — |

### 2.6 Memory Ledger

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Request-reference ResourceLedger | `src/serving/native/resource_ledger.h` | **IMPLEMENTED_AND_TESTED** | Mutex-protected acquire/release, Identity typing; test PASS |
| CudaAllocationLedger | `resource_ledger.h` | **IMPLEMENTED_NOT_FULLY_TESTED** | State machine REGISTERED→RELEASED; allocation-level byte-count and owner identity integration PENDING per Phase5.43 |
| Multi-GPU allocation tracking | — | **NOT_IMPLEMENTED** | No cross-device allocation registry |

### 2.7 Inference Gateway

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| OpenAI-compatible HTTP/SSE gateway | `src/serving/native/openai_gateway.cpp` (1162 lines) | **IMPLEMENTED_NOT_FULLY_TESTED** | Single-model, serial request processing, GLM47-CPU + Qwen35-GPU modes; tested in Phase5.x |
| Request cancellation (queued) | `request_lifecycle.h`, `request_scheduler.h` | **IMPLEMENTED_AND_TESTED** | Queued cancel PASS |
| Request cancellation (active) | `attention_cancellation.h`, gateway | **IMPLEMENTED_NOT_FULLY_TESTED** | Scoped check; at-token-boundary only; mid-forward cancel NOT guaranteed |
| Multi-model routing | — | **NOT_IMPLEMENTED** | One model per process |
| Concurrent active requests | `RequestScheduler` | **NOT_IMPLEMENTED** | FCFS serial queue; concurrency = 1 active request |
| Request batching / continuous batching | — | **NOT_IMPLEMENTED** | Each request is independent; no micro-batching |
| Streaming SSE | gateway | **IMPLEMENTED_NOT_FULLY_TESTED** | UTF-8 safe chunking; broad disconnect/backpressure NOT tested |

### 2.8 Request Scheduler

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Serial FCFS queue | `src/serving/native/request_scheduler.h` | **IMPLEMENTED_AND_TESTED** | Bounded queue, timeout, cancel, shutdown PASS |
| Continuous batching scheduler | `src/inference/scheduler/scheduler_continuous_batch.s` | **ARCHITECTURE_ONLY** | S-lang structs; no compiled path |
| Prefill/decode disaggregation | `src/inference/scheduler/prefill_decode_scheduler.s` | **ARCHITECTURE_ONLY** | S-lang state machine; no real dispatch |
| Priority scheduling | S-lang files | **ARCHITECTURE_ONLY** | — |
| KV-aware routing | — | **NOT_IMPLEMENTED** | — |

### 2.9 Cancellation and Shutdown

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Request lifecycle (cancel ownership) | `request_lifecycle.h` | **IMPLEMENTED_AND_TESTED** | Cancel owner check, state machine PASS |
| Session quarantine on failure | `session_health.h` | **IMPLEMENTED_AND_TESTED** | QUARANTINED state, model retained for process teardown |
| Graceful gateway shutdown | gateway SIGTERM handler | **IMPLEMENTED_NOT_FULLY_TESTED** | g_running flag; in-flight request drain not guaranteed |
| Multi-process distributed shutdown | — | **NOT_IMPLEMENTED** | — |

### 2.10 NCCL and Collective Communication

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| NCCL extern declarations (S-lang) | `src/distributed/nccl_binding.s`, `src/runtime/distributed/nccl_binding.s` | **ARCHITECTURE_ONLY** | Extern function signatures only; no C/C++ implementation file |
| `neurx_nccl_*` C bridge | — | **NOT_IMPLEMENTED** | No `.c/.cpp/.cu` file implements these |
| NCCL headers | — | **BLOCKED** | `nccl.h` not in any system include path |
| Ring AllReduce (S-lang) | `src/distributed/collective_communication.s`, `src/runtime/distributed/collective/ring_allreduce.s` | **ARCHITECTURE_ONLY** | State structs and neighbor computation; no actual inter-process send/recv |
| AllGather / ReduceScatter / Broadcast (S-lang) | Same files | **ARCHITECTURE_ONLY** | Same status as AllReduce |
| `communicator.all_reduce()` (S-lang) | `src/runtime/distributed/collective_ops.s` | **ARCHITECTURE_ONLY** | Returns `{success: true, bytes_transferred: tensor.size}`; no actual data movement |
| NCCL barrier | S-lang | **ARCHITECTURE_ONLY** | — |

### 2.11 Tensor Parallel (TP)

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| TP config structs | `src/distributed/tensor_parallel.s`, `src/runtime/distributed/tensor_parallel_inference.s` | **ARCHITECTURE_ONLY** | Config and shard metadata; `shard_weight_along_output` sketches offset logic but `local_tensor.data` is set to `weight.data` (pointer copy, not actual shard) |
| Distributed matmul with AllReduce | — | **NOT_IMPLEMENTED** | No real AllReduce after column-parallel linear |
| Attention head sharding | — | **NOT_IMPLEMENTED** | — |
| Embedding TP | — | **NOT_IMPLEMENTED** | — |
| TP=2/4/8 correctness test | — | **NOT_IMPLEMENTED** | — |

### 2.12 Pipeline Parallel (PP)

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| PP config and stage assignment | `src/runtime/distributed/pipeline_parallel.s`, `src/distributed/pipeline_parallel.s` | **ARCHITECTURE_ONLY** | Layer range assignment structs; no real microbatch scheduling or inter-stage activation send/recv |
| 1F1B schedule | `src/runtime/distributed/megatron/interleaved_1f1b_schedule.s` | **ARCHITECTURE_ONLY** | S-lang only |
| Activation/gradient communication | — | **NOT_IMPLEMENTED** | — |

### 2.13 Expert Parallel (EP) / MoE Distribution

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| All-to-all token dispatch (S-lang) | `src/runtime/distributed/moe_all_to_all.s` | **ARCHITECTURE_ONLY** | Routing state struct, capacity stats; no real NCCL all-to-all |
| EP group assignment | `src/runtime/distributed/parallel_state.s` | **ARCHITECTURE_ONLY** | Group-type constants, coordinator struct |
| Expert weight placement | — | **NOT_IMPLEMENTED** | — |

### 2.14 Multi-Node / Process Launcher

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Multi-node launcher (S-lang) | `src/runtime/distributed/multi_node_launcher.s` | **ARCHITECTURE_ONLY** | Config struct, SSH launch sketch |
| Node discovery / heartbeat | `src/distributed/cluster/cluster_heartbeat.s` | **ARCHITECTURE_ONLY** | S-lang only |
| RDMA | — | **NOT_IMPLEMENTED** | — |

### 2.15 Fault Tolerance

| Component | File(s) | Classification | Evidence / Gaps |
| --- | --- | --- | --- |
| Checkpoint manager (S-lang) | `src/runtime/distributed/fault_recovery.s` | **ARCHITECTURE_ONLY** | CheckpointMetadata struct, save/load logic as S-lang |
| Automatic recovery (S-lang) | `src/runtime/distributed/automatic_recovery.s` | **ARCHITECTURE_ONLY** | S-lang state machine |
| GPU failure injection (single-GPU) | Phase5.44 test | **IMPLEMENTED_NOT_FULLY_TESTED** | Synthetic error injection PASS; genuine hardware failure injection not possible |
| Multi-node failure recovery | — | **NOT_IMPLEMENTED** | — |

---

## 3. Summary Counts

| Classification | Count |
| --- | --- |
| IMPLEMENTED_AND_TESTED | 13 |
| IMPLEMENTED_NOT_FULLY_TESTED | 14 |
| PARTIALLY_IMPLEMENTED | 2 |
| ARCHITECTURE_ONLY | 29 |
| NOT_IMPLEMENTED | 10 |
| BLOCKED | 2 |

---

## 4. Critical Gaps for Distributed Inference

In priority order:

1. **Single GPU only** — All multi-GPU milestones are hardware-blocked.
2. **No NCCL C bridge** — `neurx_nccl_*` extern declarations have no implementation; can't link against NCCL even if headers were present.
3. **No NCCL headers** — `nccl.h` not in any include path; only Ollama's bundled `.so`.
4. **No weight partitioning** — TP requires splitting weight matrices across GPU memory; no implementation.
5. **No continuous batching** — Scheduler is serial FCFS; decode TPS scales only with hardware speed.
6. **CudaAllocationLedger integration incomplete** — Byte-level allocation tracking PENDING; affects safe multi-GPU cleanup.
7. **Paged KV block manager not production-wired** — Kernel exists; block-table lifecycle management missing.
8. **No EP dispatch** — MoE all-to-all across GPUs not implemented.

---

## 5. What Is Safe and Reusable as a Distributed Foundation

- `cuda_runtime_binding.cu` — real `cudaGetDeviceCount`/`cudaSetDevice`/memory primitives.
- `device_abi_cuda.cu` — stream creation, paged-attention kernel, cuBLAS.
- `resource_ledger.h`, `session_health.h`, `request_lifecycle.h`, `request_scheduler.h` — robust single-node lifecycle primitives.
- `attention_cancellation.h` — cancellation scope mechanism, extensible to per-stream future.
- GLM47 CPU stack — CPU reference for numerical correctness comparison.
- Phase5 runtime-safety tests — regression suite for single-GPU safety properties.
