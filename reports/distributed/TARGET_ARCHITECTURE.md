# NeurX Target Architecture — 100,000 B300 Servers

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

> **Important:** This document describes the target design. No component described here
> exists in implemented, executable form beyond what is noted in
> `DISTRIBUTED_CAPABILITY_AUDIT.md`. Do not treat this document as a capability claim.

---

## 1. Illustrative Scale (not hardcoded into runtime code)

| Parameter | Illustrative value |
| --- | --- |
| Servers | 100,000 |
| GPUs per server | 8 (GB300 NVL72 rack: 72 GPUs per rack) |
| Total GPUs | 800,000 |
| NVLink bandwidth | ≥ 1.8 TB/s (NVL72 within rack) |
| InfiniBand | 400 Gb/s per server (NDR) |
| HBM3e per GPU | ≥ 192 GiB |

All GPU counts, parallelism degrees and capacity values must be runtime-configurable.
No magic constants in production code.

---

## 2. Architecture Layers

```
┌─────────────────────────────────────────────────────────────────────┐
│  Layer A: Global Control Plane                                      │
│  (cluster inventory, tenant isolation, model placement, billing)    │
├─────────────────────────────────────────────────────────────────────┤
│  Layer B: Regional Cluster Manager                                  │
│  (node registry, GPU discovery, health, scheduling, upgrades)       │
├─────────────────────────────────────────────────────────────────────┤
│  Layer C: Distributed Inference Scheduler                           │
│  (TP, PP, EP, DP, PD-disaggregation, continuous batching, KV-route) │
├─────────────────────────────────────────────────────────────────────┤
│  Layer D: Native GPU Runtime (per server)                           │
│  (CUDA exec, NCCL, streams, Memory Ledger, event ownership, quarantine)│
├─────────────────────────────────────────────────────────────────────┤
│  Layer E: Hardware                                                  │
│  (B300/GB300 GPUs, NVLink, InfiniBand, NVMe, topology)             │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. Layer A — Global Control Plane

**Responsibilities:**

- Global GPU resource registry (GPU UUID, model, rack, NVLink domain).
- Multi-tenant isolation: each tenant receives a logical resource quota enforced at
  admission.
- Model registry: versioned model artifacts with weight checksums and architecture
  metadata.
- Global load balancer: routes incoming API requests to the least-loaded regional cluster
  manager, with KV-affinity hints when prefix caching is active.
- Usage metering and token billing at request granularity.
- Autoscaling signals to regional cluster managers.
- Cluster-level observability: aggregate metrics, distributed traces, capacity planning
  dashboards.

**Communication:**
- Control-plane gRPC from each regional manager (heartbeat + resource report).
- Routing decisions pushed back to regional managers via streaming gRPC.
- Not on the data-path; never involved in token-level generation loops.

**Failure boundary:**
- Loss of the global control plane must not interrupt in-flight inference.
- Regional managers maintain a local routing cache and continue serving with
  degraded admission for ≥ 60 seconds without control-plane contact.

---

## 4. Layer B — Regional Cluster Manager

**Responsibilities:**

- Node registration on startup; deregistration on graceful or detected failure.
- GPU discovery: enumerate devices per node via CUDA device APIs.
- Health monitoring: Phi-accrual failure detector or equivalent (heartbeat + history).
- Resource scheduling: assign model shards to GPU groups respecting NVLink topology.
- Rolling upgrade coordination: drain one pipeline stage at a time.
- Failure detection and isolation: quarantine GPU group on repeated NCCL or CUDA errors.

**Placement constraints:**
- Tensor-parallel (TP) groups must reside within the same NVLink domain (rack or NVL72).
- Pipeline-parallel (PP) stages may cross racks but must share InfiniBand fabric.
- Expert-parallel (EP) groups should be co-located to minimize all-to-all latency.

**Communication:**
- Node agents report GPU health, memory, temperature, and ECC errors.
- Cluster manager dispatches model placement plans via node agent RPC.

---

## 5. Layer C — Distributed Inference Scheduler

This is the core scheduling layer. It runs as a distributed process group, one process
per GPU (or one per node for the control path).

### 5.1 Parallelism Strategies

```
World = TP × PP × EP × DP
```

| Strategy | Splits | Communication | Use case |
| --- | --- | --- | --- |
| Tensor Parallel (TP) | Weight matrices along row or column dim | AllReduce after column-parallel; identity after row-parallel | Fits large layers within NVLink bandwidth |
| Pipeline Parallel (PP) | Transformer layer groups across devices | P2P activation send/recv between stages | Model too large for TP alone |
| Expert Parallel (EP) | MoE expert weights across GPU groups | All-to-All for token dispatch and result gather | Large MoE with many experts |
| Data Parallel (DP) | Independent request batches | Optional AllReduce for shared KV prefixes | Increased request throughput |
| Prefill/Decode Disaggregation | Separate GPU pools for prefill vs decode | KV transfer over NVLink/IB | Reduce TTFT/TBT interference |

### 5.2 Continuous Batching

- Incoming requests join a waiting queue.
- Each scheduler iteration selects a prefix batch for prefill (token-budget bounded) and a
  decode batch (slot-bounded by KV capacity).
- Requests transition WAITING → PREFILLING → DECODING → FINISHED or CANCELLED.
- No request monopolizes GPU cycles for more than one scheduler iteration's token budget.

### 5.3 KV-Aware Routing

- Requests with matching prompt prefixes are routed to workers holding the cached KV blocks
  for those prefixes (prefix-cache affinity).
- When no matching worker exists, the router picks the least-loaded worker.
- KV transfer between prefill and decode workers uses NVLink or RDMA depending on topology.

### 5.4 Request Cancellation

- Cancellation is propagated to the executing GPU worker via a per-request cancellation
  flag checked at token boundaries.
- KV blocks held by cancelled requests are reclaimed immediately after the in-flight forward
  returns.
- Cancellation of a queued-but-not-started request is instantaneous.

---

## 6. Layer D — Native GPU Runtime (per-server process)

This layer is what currently exists in NeurX and must be extended.

### 6.1 Existing Foundation (single GPU)

- `cuda_runtime_binding.cu`: device enumeration, memory, copy.
- `device_abi_cuda.cu`: streams, cuBLAS, paged-attention kernel.
- `resource_ledger.h`, `session_health.h`, `request_lifecycle.h`: ownership and quarantine.
- `attention_cancellation.h`: scoped per-request cancellation.

### 6.2 Multi-GPU Extension Points

```
Per-server GPU runtime
├── DeviceGroup
│   ├── device[0] context (cudaStream, allocator, ledger entry)
│   ├── device[1] context
│   └── ...
├── NCCLCommunicator
│   ├── ncclUniqueId (broadcast from rank 0)
│   ├── ncclComm_t handles per device
│   └── Explicit completion semantics (stream synchronize before returning to caller)
├── CollectiveOps
│   ├── AllReduce(buffer, count, dtype, op, stream)
│   ├── AllGather
│   ├── ReduceScatter
│   └── AllToAll (for MoE EP)
├── TensorParallelLayer
│   ├── ColumnParallelLinear(x) → local_out
│   ├── AllReduce(local_out) → out
│   └── RowParallelLinear(x) → local_out (AllReduce fused or deferred)
└── DistributedKVCache
    ├── LocalBlockPool (paged, block_size=16 or 32 tokens)
    ├── BlockTable per request
    └── KVTransfer (NVLink or IB memcpy for PD disaggregation)
```

### 6.3 Failure Isolation

Each GPU device has an independent health state:

```
IDLE → ACTIVE → COMPLETING → IDLE
                           ↓ (error)
                       QUARANTINED → process restart
```

A NCCL error on one communicator quarantines the entire TP group and signals the cluster
manager to reschedule those request slots.

### 6.4 Resource Ownership

All GPU allocations are registered with the `CudaAllocationLedger` with:
- Owner identity (request ID, tenant, session, lifecycle epoch).
- Byte count.
- Device ID.
- Allocation timestamp.

Release is only permitted when the owning lifecycle token is active and the CUDA stream
that produced the allocation has been synchronized.

---

## 7. Layer E — Hardware

### 7.1 NVIDIA B300 / GB300 NVL72

| Property | Value |
| --- | --- |
| HBM3e per GPU | ≥ 192 GiB |
| NVLink generation | 5 (NVL72 rack: all 72 GPUs fully connected) |
| NVLink bandwidth | 1.8 TB/s bidirectional per rack |
| Compute (FP8) | > 10 PFLOPS per GPU |

### 7.2 Network

| Link | Bandwidth |
| --- | --- |
| InfiniBand NDR | 400 Gb/s per server |
| RDMA | GDR (GPU Direct RDMA) for cross-node KV transfer |

### 7.3 Storage

- NVMe SSDs per server: checkpoint storage and model weight staging.
- Distributed checkpoint storage (Lustre or equivalent) for model loading at scale.

### 7.4 Topology Awareness

The scheduler must know:
- NVLink connectivity graph (which GPUs share which NVLink domain).
- InfiniBand switch topology (which servers share the same top-of-rack switch).
- NUMA locality of CPU and PCIe slots.

TP groups are placed within NVLink domains. PP stage transfers cross IB. This minimizes
the latency of the dominant communication patterns.

---

## 8. Communication Paths

```
API client
    │ HTTP/SSE
    ▼
Global Load Balancer (Layer A)
    │ gRPC
    ▼
Regional Cluster Manager (Layer B)
    │ Internal RPC (dispatch plan)
    ▼
Inference Scheduler (Layer C)
    │ Token budget, batch plan
    ▼
GPU Runtime Process (Layer D) — one per server
    │
    ├── NVLink: TP AllReduce, EP All-to-All (within rack)
    ├── IB/RDMA: PP activation, KV transfer (cross-rack)
    └── cudaStream: computation + memory on local GPUs
```

---

## 9. Failure Boundaries

| Boundary | Failure mode | Recovery |
| --- | --- | --- |
| Single GPU | CUDA async error, ECC uncorrectable | Quarantine GPU, reschedule TP group |
| TP group (NVLink domain) | NCCL timeout, partial collective | Quarantine group, in-flight requests cancelled |
| PP stage | Node disconnect | Drain pipeline, restart stage on healthy node |
| Cluster manager | Process crash | Secondary manager takes over (Raft or Paxos election) |
| Global control plane | Unavailable | Regional managers serve from cached routing state |

---

## 10. Performance Assumptions

These are design targets, not measured results. No benchmark data exists for multi-GPU
execution at any scale.

| Metric | Target condition | Note |
| --- | --- | --- |
| Prefill (TTFT) | Scales with TP bandwidth | Dominated by AllReduce latency at large TP |
| Decode TBT | Near-linear reduction with TP=8 within NVL72 | Communication must not dominate |
| EP All-to-All | < 5% of step time at 64 experts, top-4, balanced | Load balance critical |
| Cross-node PP | IB bandwidth must sustain activation tensor transfers between stages | PP bubble overhead estimated ~5–15% |
| NVLink AllReduce | 1 TB/s effective with ring or tree at TP=8 | Hardware assumption only |

No claim is made that these targets will be achieved. They define the design goals and
the benchmark targets for each milestone acceptance.
