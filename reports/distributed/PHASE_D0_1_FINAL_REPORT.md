# NeurX Phase D0.1 Final Report — Distributed Architecture Foundation

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`
Date: 2026-12-25
Hardware: 1× NVIDIA GeForce RTX 4060 Ti (16 GiB, Compute 8.9) / Intel i5-12400F / 32 GiB RAM

---

## 1. Phase D0.1 Deliverables Status

| Deliverable | Status |
| --- | --- |
| Repository capability audit | **PASS** — `DISTRIBUTED_CAPABILITY_AUDIT.md` |
| Target architecture design | **PASS** — `TARGET_ARCHITECTURE.md` |
| Hardware compatibility report | **PASS** — `HARDWARE_COMPATIBILITY.md` |
| TP implementation plan | **PASS** — `TP_IMPLEMENTATION_PLAN.md` |
| Phase D0.1 final report | **PASS** — this document |

---

## 2. Honest Current Capability Summary

### What Works Today (single GPU, single node)

| Capability | Status |
| --- | --- |
| GLM-4.7 CPU inference (47-layer, MLA, MoE) | IMPLEMENTED_AND_TESTED |
| Qwen35 BF16 CUDA inference (single GPU) | IMPLEMENTED_NOT_FULLY_TESTED |
| Byte-level BPE tokenizer | IMPLEMENTED_AND_TESTED |
| OpenAI-compatible HTTP/SSE gateway | IMPLEMENTED_NOT_FULLY_TESTED |
| Serial FCFS request queue with cancellation | IMPLEMENTED_AND_TESTED |
| Session lifecycle (quarantine, shutdown) | IMPLEMENTED_AND_TESTED |
| CudaAllocationLedger | IMPLEMENTED_NOT_FULLY_TESTED |
| Q4_K AVX2/FMA CPU optimization (1.55× speedup) | IMPLEMENTED_AND_TESTED |
| Paged attention CUDA kernel | IMPLEMENTED_NOT_FULLY_TESTED |

### What Does Not Exist as Executable Code

| Missing Capability | Required For |
| --- | --- |
| NCCL C bridge (`neurx_nccl_*.cpp`) | Any distributed communication |
| Multi-GPU device group management | D0.3+ |
| Weight partitioning for TP | D0.4 |
| Column/row-parallel linear forward | D0.4 |
| AllReduce after row-parallel | D0.4 |
| Expert Parallel all-to-all | D0.5 |
| Paged KV block manager (production) | D0.7 |
| Continuous batching scheduler | D0.7 |
| Multi-node process launcher | D0.6 |
| Cross-node KV transfer | D0.7 |
| Fault detection / automatic recovery | D0.8 |
| Global control plane | D0.9 |

All distributed S-language (`.s`) files in `src/distributed/` and
`src/runtime/distributed/` are architecture specifications and design
records, not executable code. They correctly describe the intended
architecture but must be replaced by real C++/CUDA implementations before
any distributed milestone acceptance.

---

## 3. What Was Audited and Not Found

The following items were searched for and confirmed absent:

- `neurx_nccl_init_rank`, `neurx_nccl_all_reduce_f32`, or any other
  `neurx_nccl_*` function in any `.c`, `.cpp`, or `.cu` file. The only
  implementations are S-lang `extern func` declarations.
- Any `ncclCommInitRank` or `ncclGetUniqueId` call in compiled production code.
- Any `cudaGetDeviceCount` call used to actually enumerate or assign multiple GPUs
  in the serving path (only the `cuda_runtime_binding.cu` utility function exists).
- Any NCCL header (`nccl.h`) in the system include paths.
- Any test that runs inference across two or more GPUs.
- Any weight partitioning that copies weight subsets to different GPU devices.

---

## 4. Blockers

| Blocker | Affects | Resolution |
| --- | --- | --- |
| **1 GPU available** (need ≥ 2) | Milestones 1–8 | Hardware procurement |
| **No NCCL headers** | Any NCCL compilation | Install `libnccl-dev` for CUDA 12 |
| **CudaAllocationLedger** byte-level integration PENDING | Multi-GPU safety | Close Phase5.43 items first |
| **MoE CUDA safety** PENDING items (Phase5.44) | Qwen35 safety claim | Complete Phase5.44 |
| **Paged KV block manager** not production-wired | Efficient KV scaling | Implement block allocator |

---

## 5. Single-Node Multi-GPU Execution Path (Phase D0.3)

The smallest viable path to real multi-GPU execution:

```
Step 1: Install NCCL 2.x headers and library for CUDA 12.
Step 2: Implement nccl_bridge.cpp (init, destroy, AllReduce, AllGather,
        ReduceScatter, Broadcast) with failure injection tests.
Step 3: Implement DeviceGroup: enumerate GPUs, assign streams, init NCCL
        communicator ring. Test: 2-GPU communicator init/destroy without hang.
Step 4: AllReduce correctness test: two tensors on two GPUs, AllReduce sum,
        verify result matches expected sum on both devices.
Step 5: Weight partition test: take one real weight matrix, partition 50/50,
        copy to two GPUs, verify shard byte-equality against expected slice.
Step 6: TP forward test at TP=2: single transformer layer, verify logits match
        TP=1 within tolerance.
Step 7: Full-model TP=2 inference: same prompt, same checkpoint, same sampling,
        compare token sequence against single-GPU reference.
```

None of step 2 onward can begin without at least 2 physical GPUs and NCCL headers.

---

## 6. CUDA/NCCL Dependency Summary

| Dependency | Required version | Current state |
| --- | --- | --- |
| CUDA toolkit (nvcc) | ≥ 12.0 | 12.0.140 ✓ |
| CUDA runtime | ≥ 12.0 | 13.0 (driver) ✓ |
| cuBLAS | ≥ 12.0 | Present ✓ |
| NCCL headers | ≥ 2.18 | **MISSING** ✗ |
| NCCL library | ≥ 2.18 | Partial (Ollama bundle) |
| nvcc sm_89 target | ≥ 11.8 | ✓ |
| nvcc sm_100 (B300) | ≥ 12.5 | Needs upgrade |
| InfiniBand userspace (rdma-core) | Any | Not present |

---

## 7. Existing Safety Work Preservation

Phase D0.1 did not modify any production source file. All changes are:
- New report files in `reports/distributed/`.
- No existing tests were modified.
- No existing binaries were overwritten.
- P0.6 optimization changes (`q4k.cpp`, `cpu_backend.cpp`, `q4k_test.cpp`) from the
  previous session are preserved unchanged.

---

## 8. Recommended Next Engineering Tasks (Priority Order)

### Immediate (can start now, single GPU):

1. **Close Phase5.43/44 pending items**: Allocation-level identity integration in
   `CudaAllocationLedger`; complete MoE suite and initialization exception handling.
   These are prerequisites for multi-GPU safety.

2. **Paged KV block manager**: Wire the existing paged-attention CUDA kernel to a
   real block allocator and block-table lifecycle manager. This enables efficient KV
   scaling and is a prerequisite for distributed KV transfer.

3. **Install NCCL dev package**: `apt install libnccl-dev` or equivalent. This
   unblocks the NCCL bridge implementation even on single-GPU hardware (can compile
   and unit-test communicator init logic).

4. **Implement NCCL C bridge** (`nccl_bridge.cpp`): With headers installed, write and
   test the real `neurx_nccl_*` functions against the TP=1 degenerate case.

### Requires hardware:

5. **Procure 2+ GPU test machine** (A100 or H100 with NVLink preferred).

6. **Phase D0.3**: Multi-GPU communicator init, AllReduce correctness, device group
   lifecycle.

7. **Phase D0.4**: TP=2 inference with correctness verification against single-GPU.

---

## 9. What Must Not Be Claimed

The following are not supported by any implemented and tested code:

- Multi-GPU inference of any kind.
- Tensor Parallel execution.
- NCCL communication at any scale.
- Expert Parallel dispatch.
- Continuous batching.
- Pipeline Parallel activation transfers.
- Distributed KV cache or KV transfer.
- Multi-node inference.
- Hyperscale control plane.

The S-language distributed files represent architectural intent and design exploration.
They are valuable engineering artifacts and correct design references, but they are not
executable distributed inference.
