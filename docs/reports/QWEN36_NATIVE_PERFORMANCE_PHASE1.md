# Qwen3.6-35B-A3B native CUDA performance phase 1

The original acceptance run measured 42.45 s TTFT and 1.10 decode token/s. A fresh uninstrumented run through `make inference` measured 38.55 s and 0.964 token/s on the existing worktree. The same 30-token prompt and 32-token output limit were used in both. Driver 580.159.03 reported an RTX 4060 Ti with 16,380 MiB and PCIe Gen4 ×8. The worktree started on `main` at `8636944c323da8f7da33e1c15501be2464e49903` with the existing native inference changes.

## Baseline breakdown

These are synchronized CUPTI and timed `pread` observations for a 30-token prefill and 7 incremental decode steps. The profiling run spent 27.02 s in prefill and 5.85 s across the decode window. Window start and end use the first layer norm and vocabulary D2H copies. The instrumented run is separate from the benchmark runs.

| Activity | Prefill | Seven decode steps | Measurement |
| --- | ---: | ---: | --- |
| Expert weight reads | 14.626 s | 2.772 s | Calls of at least 1 MiB, 60.398 GB and 14.093 GB |
| Host-to-device transfers | 6.080 s | 1.404 s | 60.448 GB and 14.105 GB |
| All kernels | 6.600 s | 1.819 s | 41,853 and 12,831 kernel launches |
| Expert gate/up | 4.097 s | 0.955 s | 9,600 and 2,240 launches |
| DeltaNet projections | 0.925 s | 0.215 s | GPU kernel time |
| Expert down and routed accumulation | 0.591 s | 0.140 s | GPU kernel time |
| Shared expert gate/up | 0.516 s | 0.119 s | GPU kernel time |
| Full Attention linear projections | 0.216 s | 0.120 s | GPU kernel time |
| MoE router projection | 0.009 s | 0.060 s | GPU kernel time |
| Host routing interval | 0.00424 s | 0.00218 s | Router logits D2H return to route table upload |
| Full Attention GQA | 0.023 s | 0.040 s | GPU kernel time |
| LM head | 0.006 s | 0.045 s | GPU kernel time |
| CUDA launch API | 0.245 s | 0.060 s | CPU-side CUDA API durations |
| CUDA memcpy API | 8.155 s | 1.878 s | Includes CPU-side staging and synchronization |

Activity times overlap. CUDA API durations include waits and should not be added to GPU event durations. Effective H2D throughput during actual transfer activity was 9.94 GB/s in prefill and 10.05 GB/s in decode. Decode read about 2.013 GB of routed weights per token. The launch APIs accounted for under 1.1% of the observed wall time in either phase. The uninstrumented fresh baseline used 34.77 s of user CPU time and 30.60 s of system CPU time, including startup and all 32 generated tokens.

Full Attention allocates 80 MiB of FP32 K/V storage across ten layers at the 2,048-token capacity. Baseline traces show 1,228,800 bytes of D2D K/V writes in prefill and 40,960 bytes per decode step. The GQA timing above includes reads from K/V during attention. Other D2H activation and logits copies in the trace totaled 57.52 MB in prefill and 20.14 MB across seven decode steps.

The profile identified repeated routed expert weight reads and transfers, followed by expert gate/up compute. An earlier host-only trace of the same prompt spent 18.99 s in expert reads during a 32.72 s prefill, compared with 14.63 s of reads during the 27.02 s full CUPTI trace. The fresh uninstrumented 32-token baseline logged 56,039,848 filesystem input blocks. These measurements explain the dominant work and the run-to-run I/O sensitivity. The historical 42.45 s run has aggregate telemetry, so its exact operator times cannot be recovered retrospectively.

Within the 30-token prompt, the 9,600 routed assignments referenced only 3,201 distinct layer and expert pairs. In the seven decode steps, replaying the observed expert IDs through a cold 16-entry per-layer LRU predicted a 42.6% hit rate. This justified reuse of immutable weights in both phases.

## Changes

- Multi-token forward groups routed work by expert and shares the upload slot across its assigned token rows. Each row accumulates in its previous ascending expert-ID order. The grouping uses the same projection, BF16 rounding and expert arithmetic.
- Single-token native forward uses up to 16 immutable expert entries per layer. Prefill uses the original upload slot and does not insert grouped uploads into the decode cache. Optional cache storage is included in device budget checks. Cache admission happens after the base session and LM head have allocated their buffers. It uses the remaining device budget and headroom and enables the cache only at or above the configured top-K capacity. Both reuse paths require an immutable-weight loader. Diagnostic forwards retain the uncached path.
- The added probe checks reduced loader invocations, exact BF16 output equality and LRU eviction. The existing tolerances remain in place.

## Measurement limits

The installed Nsight Systems importer failed to import the captured QDSTRM. CUPTI from the existing pinned Torch environment provided the CUDA activity timeline directly. Nsight Compute returned `ERR_NVGPUCTRPERM` for GPU hardware counters, so device DRAM GB/s is unavailable. H2D GB/s in this report is calculated from actual CUPTI transfer bytes and durations. The host denied perf sampling at `perf_event_paranoid=4`. Host read timings, route intervals, CUDA API measurements and CPU process totals remain available.


## Reproduction

The data directory is `artifact/build/qwen35_native/perf_phase1/final`. It contains the saved baseline and optimized binaries and their SHA-256 hashes. The benchmark runner alternates the binaries in the order A/B, B/A, A/B, samples the device every 200 ms, and compares each 32-token output against the first baseline output. The measurements use the prevailing page cache. No cache flush or GPU clock pinning was applied.

```bash
d="$PWD/artifact/build/qwen35_native/perf_phase1/final"
model=/app/shuwen/model/Qwen3.6-35B-A3B
bash "$d/benchmark.sh"
make inference CHAT_MODEL_PATH="$model" < "$d/prompt.txt"
cp_include="$PWD/artifact/reference-env/lib/python3.12/site-packages/nvidia/cuda_cupti"
gcc -O2 -fPIC -shared -I "$cp_include/include" tool/profiling/qwen_cuda_activity.c \
  -L "$cp_include/lib" -l:libcupti.so.12 -ldl -pthread -o "$d/profile.so"
NEURX_PERF_TRACE="$d/reproduced_events.csv" LD_LIBRARY_PATH="$cp_include/lib" \
  LD_PRELOAD="$d/profile.so" "$d/optimized_chat" "$model" 8 < "$d/prompt.txt"
python3 tool/profiling/qwen_cuda_summary.py "$d/reproduced_events.csv"
```

## Before and after on the RTX 4060 Ti

Medians of three interleaved, uninstrumented runs per binary. All six generated the same 32-token text byte for byte. TTFT begins after model initialization and tokenization. Decode time covers 31 incremental steps.

| Metric | Baseline | Optimized | Change |
| --- | ---: | ---: | ---: |
| Checkpoint metadata load | 0.00614 s | 0.00609 s | Within run variation |
| Weight binding and GPU initialization | 8.505 s | 8.290 s | 0.215 s lower |
| Prefill | 19.701 s | 12.690 s | 35.6% lower |
| TTFT | 19.701 s | 12.690 s | 35.6% lower |
| Decode total | 20.358 s | 16.298 s | 19.9% lower |
| Decode TPOT | 0.65669 s | 0.52575 s | 19.9% lower |
| Decode throughput | 1.52278 token/s | 1.90204 token/s | 24.9% higher |
| Peak sampled device-wide VRAM | 5,323 MiB | 9,163 MiB | 3,840 MiB higher |
| Tracked device allocation | 4,963,613,472 bytes | 8,990,145,312 bytes | 4,026,531,840 bytes higher |
| Peak process RSS | 359,612 KiB | 359,484 KiB | Within run variation |
| User CPU time | 26.53 s | 21.57 s | 4.96 s lower |
| System CPU time | 17.22 s | 11.59 s | 5.63 s lower |
| Median run-average GPU utilization | 53.17% | 50.37% | Includes model load and both phases |

The median filesystem input counters were close, at 22,959,792 and 22,936,920 blocks. These counters track physical I/O rather than the bytes requested by the application. The CUPTI and syscall traces show which application transfers and reads were removed.

The TTFT ranges were 19.481–19.757 s and 12.544–12.877 s. Decode throughput ranges were 1.511–1.561 and 1.902–1.937 token/s. The optimized official `make inference` run passed preflight, generated 32 tokens, and exited 0 with 12.803 s TTFT and 1.898 decode token/s. The historical 42.45 s and 1.10 token/s acceptance figures are context. The interleaved baseline is the denominator for speedup claims.

## Matched operator traces

The following CUPTI trace pair uses the saved final binaries, the same prompt, and an 8-token output limit. The noninstrumented benchmark above is the source of the speedup claims.

| Metric | Prefill baseline | Prefill optimized | 7-step decode baseline | 7-step decode optimized |
| --- | ---: | ---: | ---: | ---: |
| Phase window | 19.869 s | 12.845 s | 4.300 s | 3.613 s |
| Expert uploads | 9,600 | 3,201 | 2,240 | 1,285 |
| Expert checkpoint read time | 9.350 s | 5.462 s | 1.713 s | 1.316 s |
| Total H2D volume | 60.448 GB | 20.189 GB | 14.105 GB | 8.096 GB |
| H2D activity | 5.604 s | 1.992 s | 1.267 s | 0.745 s |
| Active H2D bandwidth | 10.79 GB/s | 10.13 GB/s | 11.13 GB/s | 10.87 GB/s |
| All CUDA kernel time | 6.604 s | 6.437 s | 1.819 s | 1.824 s |
| Expert gate/up | 4.099 s | 3.986 s | 0.956 s | 0.950 s |
| Expert down and accumulation | 0.591 s | 0.575 s | 0.140 s | 0.150 s |
| DeltaNet projections | 0.926 s | 0.905 s | 0.215 s | 0.214 s |
| MoE GPU router | 0.00877 s | 0.00854 s | 0.06014 s | 0.06002 s |
| Host route interval | 0.00434 s | 0.00707 s | 0.00153 s | 0.00180 s |
| GQA | 0.02281 s | 0.02222 s | 0.03964 s | 0.03968 s |
| CUDA launch API | 0.174 s | 0.178 s | 0.041 s | 0.044 s |
| Sampled GPU utilization | 54.5% | 61.2% | 71.1% | 68.1% |
| Sampled memory controller busy | 3.0% | 3.8% | 4.6% | 8.3% |

Expert upload counts follow from two large checkpoint reads per upload in the trace. The decode cache avoided 955 uploads and achieved a 42.6% hit rate in this window. The kernel counts were 41,853 for prefill and 12,831 for decode on both binaries. Operator times and host API intervals can overlap. The two changes reduce weight traffic while leaving the per-token numerical operations in place. Expert gate/up remains the largest kernel and checkpoint reads remain substantial. The measured CUDA launch and KV costs did not justify making CUDA Graphs or KV management part of these changes.

## Numerical and memory correctness

The optimized 40-layer trace and final logits for token IDs 42 and 43 were byte-identical to the saved pre-optimization trace. The optimized native session also matched multi-token prefill and incremental decode on real weights with maximum absolute difference 0, including a chunk boundary. The focused MoE test verifies overlap reuse, LRU eviction, budget rejection, and preservation of mutable-loader dispatch.

The pinned independent PyTorch BF16 check returned top-1 token 20 for both paths. Logits had maximum absolute error 0.15625, mean absolute error 0.0272510, maximum relative error 303.54545 with the existing denominator floor, and relative L2 error 0.00921397. NaN and Inf counts were zero. Per-layer and sublayer diagnostics are in `final/reference.json` under the phase data directory. This numerical check covers the two-token fixture.

Full-model CUDA memcheck and initcheck each returned zero errors with cache allocations active. The probe tracked 8,783,466,272 device bytes at context 64 and chunk size 2. Formal generation and each benchmark used the production context and decoder.

A startup-only admission probe also initialized the real model with context capacity 131,072 and chunk size 2. It tracked 12,639,604,512 device bytes within the 12,884,901,888-byte budget. This exercises cache sizing with a larger mandatory KV allocation. It does not measure generation at that context length.
