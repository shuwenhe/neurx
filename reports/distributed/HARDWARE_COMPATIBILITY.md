# NeurX Hardware Compatibility — Phase D0.1

Commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`

## 1. Current Hardware

| Property | Value | Status |
| --- | --- | --- |
| GPU | NVIDIA GeForce RTX 4060 Ti | Present |
| GPU count | **1** | Present |
| GPU memory | 16,380 MiB | Present |
| Compute capability | 8.9 (Ada Lovelace) | Present |
| Driver | 580.196.07 | Present |
| CUDA runtime | 13.0 (driver) | Present |
| CUDA toolkit (nvcc) | 12.0.140 | Present |
| NVLink | None | **Absent** |
| PCIe P2P | N/A (1 GPU) | **N/A** |
| InfiniBand | None | **Absent** |
| RDMA | None | **Absent** |
| NCCL headers (`nccl.h`) | Not installed | **BLOCKED** |
| NCCL shared library | Ollama bundle at `/usr/local/lib/ollama/mlx_cuda_v13/libnccl.so.2.29.2` | Present but **not in standard path** |

---

## 2. CUDA Compilation Capability

```
nvcc -std=c++17 -o /tmp/test2 /tmp/test2.cu  →  PASS
./test2  →  "CUDA device count: 1"
```

CUDA device enumeration, memory allocation, kernel launch, and synchronous memcpy
are all functional on this machine.

cuBLAS and cuBLASLt headers are present in `/usr/include/` and the existing
Qwen35/HF decoder stack has compiled and executed successfully in prior phases.

---

## 3. NCCL Status

| Item | Status | Detail |
| --- | --- | --- |
| `nccl.h` header | **BLOCKED** | Not found in any system include path; find across filesystem found no nccl.h |
| `libnccl.so` | **Partially present** | Ollama's private build at non-standard path; version 2.29.2 |
| Usable for NeurX build | **NO** | No header = cannot compile NCCL-using code; Ollama's .so is not guaranteed to match our CUDA toolkit version (12.0 toolkit vs runtime 13.0) |
| Required action | Install NCCL 2.x development package for CUDA 12.x | `apt install libnccl-dev` or manual install from NVIDIA |

### NCCL Installation Requirements

For the first multi-GPU milestone, NCCL must be installed from NVIDIA's official
repository matching the CUDA toolkit version:

```bash
# Example (requires NVIDIA developer account / CUDA repository configured):
apt install libnccl2 libnccl-dev
# or
pip install nvidia-nccl-cu12  # Python wheel includes headers
```

The NCCL version must match the installed CUDA toolkit (12.x) and the GPU driver.
Current driver 580.196.07 supports NCCL 2.x for CUDA 12.

---

## 4. Multi-GPU Milestone Hardware Requirements

### Milestone 1 — 1 Server, 2 GPUs (BLOCKED)

| Requirement | Current | Required |
| --- | --- | --- |
| GPU count | 1 | 2 |
| PCIe P2P or NVLink | None | PCIe P2P (minimum) |
| NCCL headers | Absent | Present |
| Same CUDA toolkit across both GPUs | N/A | Yes |

**Status: BLOCKED on hardware.** No multi-GPU work can be tested on this machine.

### Milestone 2 — 1 Server, 8 GPUs (BLOCKED)

Requires 8 GPUs, ideally with NVLink for TP AllReduce bandwidth. A system with
8× A100-80G or 8× H100-80G SXM and NVLink 3/4 or equivalent.

### Milestone 3 — 1 GB300 NVL72 rack (BLOCKED)

72× B300 GPUs per rack, fully NVLink-connected. Not commercially available as of
the audit date. Engineering preview hardware required.

---

## 5. B300/GB300 Compatibility Assessment

The existing NeurX codebase uses:
- BF16 compute (fully supported on B300).
- Paged attention kernel (needs kernel update for B300 compute capability 10.0 / sm_100).
- cuBLAS (compatible via forward compatibility).
- Flash attention: **NOT IMPLEMENTED** in NeurX; would need FlashAttention-3 or
  native FlashMLA for B300.
- FP8: kernel exists in device_abi_cuda.cu with partial implementation; not tested.

| Capability | B300 / sm_100 | Current code | Gap |
| --- | --- | --- | --- |
| BF16 matmul | Native | Yes | None |
| FP8 | Native Transformer Engine | Partial | Needs Transformer Engine integration |
| Flash attention | FlashAttention-3 | Not implemented | Significant |
| paged attention | Needs sm_100 kernel | sm_89 kernel | Recompile + verify |
| NVLink 5 collectives | NCCL 2.22+ | No NCCL at all | Full implementation needed |
| nvcc sm_100 target | nvcc ≥ 12.5 | 12.0 | Toolkit upgrade needed |

---

## 6. Recommended Hardware Procurement Path

For Phase D0.3 (first real multi-GPU milestone):

**Minimum acceptable:**
- 1 server with 2–4 NVIDIA A100 40G (PCIe) or H100 80G (SXM)
- NVLink 3/4 preferred
- NCCL 2.18+ installed with matching headers
- nvcc 12.x matching driver

**Preferred for TP=8 validation:**
- DGX A100 or DGX H100 (8 GPUs, NVSwitch / NVLink 3/4)
- 400 Gb/s InfiniBand for future cross-node tests

**Not required for D0.3:** B300 hardware. B300 compatibility is a D0.6+ concern.

---

## 7. What Can Be Done on Current Hardware

The following work does not require additional GPUs and can proceed now:

1. Write and compile the NCCL C bridge (`neurx_nccl_*.cpp`) against installed NCCL headers
   (once installed).
2. Implement the TP weight partitioning logic in C++ (single-GPU correctness test with
   TP=1).
3. Implement the paged KV block manager (single-GPU, single-request).
4. Close the CudaAllocationLedger integration gaps from Phase5.43/44.
5. Implement NCCL communicator init/destroy with failure injection tests (requires NCCL).
6. Write Tensor Parallel correctness test at TP=1 (degenerate case, all weights on one GPU).
7. Performance profiling of single-GPU decode to establish the baseline before TP.
