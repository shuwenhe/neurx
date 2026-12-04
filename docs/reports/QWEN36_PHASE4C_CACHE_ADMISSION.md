# Qwen3.6 Phase 4C — expert cache admission

**PARTIAL**. Current inference is C++/CUDA; no S compiler changes.

NeurX initial HEAD `cb95e729ecfa391c7e73633d5855a2d2091b2393`; current HEAD `cb95e729ecfa391c7e73633d5855a2d2091b2393`. GPU RTX 4060 Ti 16,380 MiB; driver 580.159.03; nvcc 12.0.140. Background desktop processes share the GPU.

## Allocation audit

Model dimensions: 40 layers, hidden 2048, intermediate 512, top-k 8. Each layer/slot requires gate+up 8,388,608 bytes and down 4,194,304 bytes (BF16), total 6 MiB. Forty layers therefore require 240 MiB per slot group; eight groups require 1,920 MiB of requested GPU weight storage. Host metadata and CUDA allocator internal overhead are additional. Allocation sizes for this model are multiples of 512 bytes; that does not establish actual CUDA allocator overhead. The session reserves 512 MiB headroom for runtime/workspaces, but actual peak workspace and allocator overhead have not been fully bounded.

Cache entries are per-layer expert IDs with LRU replacement. Misses read gate/up and down slices with `pread` and synchronously copy to GPU. Grouped prefill can seed the final row; decode reuses entries. Metadata resides in host vectors. Cache memory is admitted after mandatory layers and head; fixed top-k is never reduced.

Changes: per-layer caches reject fewer than top-k slots; an explicit `NEURX_QWEN_CACHE_BUDGET_BYTES` is checked before model allocation, then against device budget and free GPU memory after a 512 MiB reserve. A failure while enabling layers throws while the layer owners are local, so earlier layers are destroyed rather than returned in a partial session. Optional `NEURX_QWEN_REPORT_CACHE=1` records actual per-layer slots and lifetime counters. The default budget retains the existing 28-slot ceiling.

## Negative admission

| Budget MiB | Exit | Diagnostic | GPU free before/after MiB |
| ---: | ---: | --- | --- |
| 256 | 1 | `NeurX Qwen3.5 MoE: expert cache admission rejected: insufficient expert cache capacity; requested_cache_budget=268435456 minimum_required_budget=2013265920 available_gpu_memory=14786101248 required_slots=8 available_slots=1` | 14228, 1721 / 14227, 1722 |
| 512 | 1 | `NeurX Qwen3.5 MoE: expert cache admission rejected: insufficient expert cache capacity; requested_cache_budget=536870912 minimum_required_budget=2013265920 available_gpu_memory=14786101248 required_slots=8 available_slots=2` | 14227, 1722 / 14227, 1722 |
| 1024 | 1 | `NeurX Qwen3.5 MoE: expert cache admission rejected: insufficient expert cache capacity; requested_cache_budget=1073741824 minimum_required_budget=2013265920 available_gpu_memory=14788132864 required_slots=8 available_slots=4` | 14227, 1722 / 14229, 1720 |

Device free/used figures are device-wide snapshots; desktop activity can change them. These negative cases reject before constructing layers.

## Capacity experiments

Each run uses the same English 25-token prompt and 8-token output cap twice in one process. The first request starts with an empty expert cache; the second reuses it. The OS page cache was not cleared. CUDA cache counters below are cumulative across both requests; H2D counts cover only cache misses, not grouped-prefill bypasses.

| Run | Exit | Layer slots | First TTFT / tok/s | Warm TTFT / tok/s | Hits / misses / evictions | Peak device-used MiB |
| --- | ---: | --- | --- | --- | --- | ---: |
| cache-2g-1 | 0 | 40 layers × 8 | 22.8515 s / 0.563028 | 22.547 s / 0.559317 | 1214/3906/3586 | 8772 |
| cache-2g-2 | 0 | 40 layers × 8 | 23.88 s / 0.562697 | 31.2748 s / 0.55057 | 1214/3906/3586 | 8854 |
| cache-2g-3 | 0 | 40 layers × 8 | 23.8297 s / 0.551504 | 23.395 s / 0.54114 | 1214/3906/3586 | 8857 |
| cache-4g-1 | 0 | 40 layers × 17 | 24.298 s / 0.648228 | 22.9946 s / 0.722597 | 2252/2868/2188 | 11021 |
| cache-4g-2 | 0 | 40 layers × 17 | 23.4878 s / 0.691782 | 21.2495 s / 0.735446 | 2252/2868/2188 | 11019 |
| cache-4g-3 | 0 | 40 layers × 17 | 23.1092 s / 0.675131 | 22.9021 s / 0.735843 | 2252/2868/2188 | 11022 |

Synthetic GPU counter check: 8 requests, 3 hits, 5 misses, 3 evictions and 240 cache-transfer bytes; loader invocation count matched 5. Cache metrics represent completed successful cache operations; raw logs include occupancy and load timings. The optional counters are cumulative over both requests.

CUPTI single-request traces: 2 GiB / 4 GiB respectively requested 29.738 / 26.906 GB in >=1 MiB `pread` calls and recorded 30.073 / 27.242 GB of expert-sized H2D copies. These are instrumented whole-process counts including initialization, and size matching can include unrelated weights. `pread` includes page-cache hits, so it is not physical disk traffic; per-process `/proc` samples appear in the metrics JSON.

Rollback fault injection: `expert cache admission rejected: CUDA cache allocation failed; all layers rolled back; requested_cache_budget=2147483648 minimum_required_budget=2013265920 available_gpu_memory=9716760576 required_slots=8 available_slots=31; after_second_free=14722990080 repeat_delta=32833536; before_free=14776729600 after_free=14690156544 delta=-86573056`. Injection forces failure before the fourth layer allocation in an isolated copy; repeated device-wide free-memory observations are affected by desktop activity and do not prove that all possible CUDA allocation failures release every resource.

Numerics: real-model probe exit 0; comparison with the historical fixed-input trace: `trace_cmp_exit=0` (zero means byte-identical). Independent BF16 reference exit 0; relative L2 0.009213974587524371, max absolute error 0.15625, top-1 20/20 and nonfinite count 0. Its script does not enforce an accepted model-logit error threshold; overall numerical gate remains PARTIAL.

Sanitizers on synthetic cache insertion/hit/eviction probe: memcheck=0, initcheck=0, racecheck=0, synccheck=0; these do not cover every real-model path. Fresh CUDA layer/stack regression exit=1: 42/43 passed; `test_b5_memory_scales_with_depth` failed a device-wide free-memory monotonicity assertion (2,097,152 versus 1,835,008 bytes). Its precisely tracked allocation sizes scaled from 6,672 to 67,936 bytes across 1–8 layers; three isolated reruns of that test passed. Shared GPU free-memory sampling is susceptible to other workloads; this does not erase the original failure. Real-model memcheck/initcheck exits are 0/0.

Across three independent samples per budget, first-request decode medians were 0.562697 and 0.675131 token/s for 2 GiB and 4 GiB, respectively; warm medians were 0.550570 and 0.735446 token/s. The three 2 GiB samples preceded the three 4 GiB samples, so time-varying load and page-cache state are confounders. No speedup over the original 28-slot default is established.

All 12 generated eight-token texts matched. The cache persists across model reset because the experts are immutable; there is no explicit cache invalidation/reset API, so an independent cache-clear operation is not tested. The original three-sample experiments used `qwen35_chat`; subsequent overflow and preliminary-free-memory checks were added, and `qwen35_chat_verified` separately passed all three negative cases plus one real request for each valid budget. Binary hashes are recorded in `binary-sha256.txt`.

Budget-specific fixed-input probe: 2 GiB exit 0, 4 GiB exit 0; both produced byte-identical 40-layer and logits traces against the earlier native trace, and their actual cache prefill/decode logits matched exactly. This is a native regression threshold of exact equality, not an acceptance tolerance for the independent BF16 reference. The real-layer probe exit 0 also exercises cache reuse, eviction, output equality and two real layers.

## Gates

| Gate | Status |
| --- | --- |
| A | PASS source BF16 tensor calculation |
| B | PASS weight bytes; host metadata and allocator overhead extra |
| C | PASS |
| D | PASS |
| E | PASS |
| F | PASS for completed runs |
| G | PARTIAL: repeated fault-injection showed no continuing device-wide decrease; allocator overhead and cleanup failures not fully validated |
| H | PARTIAL: real-model numerical validation not complete |
| I | PASS for synthetic cache insertion/lookup/eviction paths only |
| J | PARTIAL: complete allocator-overhead, cache reset and full regression evidence pending |

Exact command manifest `commands.txt`, per-run argv/environment JSON, logs, samples and source used for the fault-injection test are in `/app/shuwen/neurx/artifact/build/qwen36_phase4c_gEudEEV6`. See the two machine-readable JSON reports for per-layer counters and samples. No commit or push was made.
