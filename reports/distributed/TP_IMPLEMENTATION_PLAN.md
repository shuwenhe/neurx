# Tensor Parallel Implementation Plan — NeurX Phase D0.4

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

> **Prerequisite:** Phase D0.3 (single-node multi-GPU foundation with real NCCL) must
> be complete before any step in this plan is executed.
> Phase D0.3 is currently BLOCKED on hardware (1 GPU available, need ≥ 2).

---

## 1. Objective

Implement Tensor Parallel (TP) inference that:

1. Partitions weight matrices from an existing checkpoint across TP ranks.
2. Executes column-parallel and row-parallel linear operations on separate GPUs.
3. Performs AllReduce to collect results after row-parallel layers.
4. Produces numerically identical logits to the single-GPU reference (within float
   rounding tolerance).
5. Is independently testable at TP=1, TP=2, TP=4, and TP=8.

---

## 2. TP Fundamentals

### Column-Parallel Linear (attention QKV projection, FFN gate/up)

```
Weight W [out_features, in_features]
Shard:  W_local [out_features / TP, in_features]  on each rank

Forward:  local_out = X @ W_local.T          (local matmul, no comm)
Followed: nothing (outputs concatenated implicitly via head assignment)
```

### Row-Parallel Linear (attention output projection, FFN down)

```
Weight W [out_features, in_features]
Shard:  W_local [out_features, in_features / TP]  on each rank

Forward:  local_out = X_local @ W_local.T    (local matmul)
AllReduce: out = AllReduce(local_out)         (sum across TP ranks)
```

For MHA: heads are sharded — each rank owns `num_heads / TP` heads completely.
This avoids cross-GPU communication during attention score computation.

---

## 3. Prerequisites (all BLOCKED currently)

| Prerequisite | Status | Action |
| --- | --- | --- |
| ≥ 2 physical GPUs | BLOCKED | Hardware procurement |
| NCCL headers installed | BLOCKED | `libnccl-dev` install |
| NCCL C bridge (`neurx_nccl_*.cpp`) | NOT_IMPLEMENTED | Implement in D0.3 |
| NCCL communicator init/destroy | NOT_IMPLEMENTED | Implement in D0.3 |
| AllReduce over stream | NOT_IMPLEMENTED | Implement in D0.3 |
| CudaAllocationLedger multi-device | PENDING | Close Phase5.43 gaps |

---

## 4. Implementation Steps

### Step 1: NCCL C Bridge (D0.3 prerequisite)

Create `src/runtime/distributed/nccl_bridge.cpp`:

```cpp
// Real implementation — no simulation
#include <nccl.h>
#include <cuda_runtime.h>
#include <stdexcept>

static void check_nccl(ncclResult_t r, const char* op) {
    if (r != ncclSuccess) throw std::runtime_error(std::string(op) + ": " + ncclGetErrorString(r));
}

extern "C" int64_t neurx_nccl_init_comm(int rank, int world_size, void* unique_id_bytes) {
    ncclComm_t comm;
    check_nccl(ncclCommInitRank(&comm, world_size,
        *reinterpret_cast<ncclUniqueId*>(unique_id_bytes), rank), "ncclCommInitRank");
    return reinterpret_cast<int64_t>(comm);
}

extern "C" void neurx_nccl_destroy_comm(int64_t handle) {
    ncclCommDestroy(reinterpret_cast<ncclComm_t>(handle));
}

extern "C" int neurx_nccl_all_reduce_f32(int64_t comm_handle,
    const float* send, float* recv, size_t count, cudaStream_t stream) {
    return ncclAllReduce(send, recv, count, ncclFloat,
        ncclSum, reinterpret_cast<ncclComm_t>(comm_handle), stream);
}
// ... AllGather, ReduceScatter, Broadcast
```

Requirements:
- Each function must be tested with failure injection before use in production.
- `neurx_nccl_destroy_comm` must be safe to call after partial init.
- NCCL errors must propagate to the caller; no silent failure.

### Step 2: Multi-Device Context (D0.3)

Create `src/runtime/distributed/multi_device_context.{h,cpp}`:

```cpp
struct DeviceContext {
    int device_id;
    cudaStream_t compute_stream;
    cudaStream_t comm_stream;
    ncclComm_t nccl_comm;
    CudaAllocationLedger ledger;
};

// One per GPU in the TP group
struct TensorParallelGroup {
    int tp_size;
    int rank;
    std::vector<DeviceContext> devices;
    // init: ncclGetUniqueId on rank 0, broadcast, ncclCommInitRank on each
    void initialize(int tp_size, int global_rank);
    void destroy();  // safe even after partial init
};
```

Requirements:
- `initialize()` must clean up all successfully created communicators if any
  `ncclCommInitRank` fails.
- Must not make cross-device pointer assumptions.

### Step 3: Weight Partitioning

Create `src/runtime/distributed/weight_partition.{h,cpp}`:

```cpp
// Split weight tensor along a dimension and copy shard to device.
// Source weight is on host (mmap). Destination is device allocation.
struct WeightShard {
    void* device_ptr;
    size_t rows, cols;
    int device_id;
    CudaAllocationLedger::Id ledger_id;
};

WeightShard partition_column_parallel(
    const void* host_weight, size_t total_rows, size_t cols,
    int tp_rank, int tp_size, int device_id, int dtype,
    CudaAllocationLedger& ledger);

WeightShard partition_row_parallel(
    const void* host_weight, size_t rows, size_t total_cols,
    int tp_rank, int tp_size, int device_id, int dtype,
    CudaAllocationLedger& ledger);
```

Requirements:
- Must use `cudaMemcpy` for the shard transfer; never keep a pointer to the host
  mmap and treat it as device memory.
- Shard offset and size must be validated against total weight dimensions.
- All device allocations registered in ledger before any CUDA work.

### Step 4: TP Linear Forward

Extend `device_abi_cuda.cu` or create `tp_linear.cu`:

```cpp
// Column-parallel: local matmul, no AllReduce
void tp_column_linear_forward(
    const float* x, const float* weight_shard,
    float* local_out,
    int batch, int in_features, int local_out_features,
    cudaStream_t stream);

// Row-parallel: local matmul + AllReduce
void tp_row_linear_forward(
    const float* x_local, const float* weight_shard,
    float* out,
    int batch, int in_features_local, int out_features,
    ncclComm_t comm, cudaStream_t stream);
// (AllReduce issued on stream before returning)
```

Requirements:
- AllReduce must complete before `out` is consumed by the next layer.
- If `tp_size == 1`, row-parallel skips the AllReduce (identity case = single-GPU mode).

### Step 5: TP Attention

For MHA with TP=N:
- Each rank owns `num_heads / N` complete Q/K/V heads.
- Q projection is column-parallel (each rank produces its head outputs).
- K/V cache entries are split by head across ranks (each rank's cache holds its heads).
- Attention scores computed locally per rank.
- Output projection is row-parallel (AllReduce after).

This requires verifying that K/V cache indexing is compatible with the head split.

### Step 6: Correctness Test

Create `tests/distributed/tp_correctness_test.cpp`:

```
1. Load model on CPU (reference).
2. Run single-GPU forward → reference_logits.
3. Partition weights for TP=2 (or 4, 8).
4. Run TP forward on 2 GPUs.
5. AllReduce produces final logits.
6. Assert max(abs(tp_logits - reference_logits)) < threshold.
7. Assert argmax matches.
```

The correctness test must pass before any performance claim is made.

### Step 7: Performance Benchmark

After correctness: measure per-token latency and AllReduce overhead as separate
components. Report:

| TP | Prefill (s) | Decode (ms/token) | AllReduce (ms) | AllReduce fraction |
| --- | --- | --- | --- | --- |
| 1 | baseline | baseline | 0 | 0% |
| 2 | measured | measured | measured | % |
| 4 | measured | measured | measured | % |
| 8 | measured | measured | measured | % |

Do not report without actual measurements.

---

## 5. What Not to Do

- Do not reuse S-lang `tensor_parallel.s` as executable inference code; it must be
  replaced by C++/CUDA.
- Do not declare TP support because structs or S-lang functions exist.
- Do not simulate AllReduce; it must call real NCCL.
- Do not skip the TP=1 correctness test; it validates the partitioning logic without
  communication.

---

## 6. Acceptance Criteria for TP

| Criterion | Required |
| --- | --- |
| TP=1 logits match single-GPU reference | max abs error < 1e-3 |
| TP=2 logits match single-GPU reference | max abs error < 1e-3 |
| TP=4 logits match (if hardware available) | max abs error < 1e-3 |
| Argmax token matches at every position | 100% |
| AllReduce measured separately | Reported in ms |
| Failure injection: NCCL error on one rank | Quarantine TP group, no hang |
| Memory: no cross-device pointer use | ASan/CUDA memcheck clean |
| TP=1 backward compatibility with single-GPU | Single-GPU path unchanged |
