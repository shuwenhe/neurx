# Qwen3.6 Phase 4B — inference validation

**Status: PARTIAL.** Measurements below are newly executed unless explicitly labelled historical. The existing inference route is C++/CUDA; native S-to-CUDA remains unverified.

Repositories: NeurX `main` HEAD `6f2a61c2fb8833ac20d3b657a09aba04cd4cbae8`; S `main` HEAD `7077376555947812469d84d8d28abdc989bea46a`. Current NeurX HEAD at report time `cb95e729ecfa391c7e73633d5855a2d2091b2393`; it advanced externally during testing, with no inference source changes in the intervening commit. Model `/app/shuwen/model/Qwen3.6-35B-A3B`; 26 shards and 1045 BF16 tensors. Header, index, byte ranges and non-overlap passed; full payload cryptographic integrity was not tested. GPU RTX 4060 Ti 16,380 MiB; driver 580.159.03, nvcc 12.0.140, compute capability 8.9 and BF16 supported. GPU was shared with desktop processes.

## Real inference

Command from repository root (English prompt substituted in its run):

```bash
printf '你好，请用一句话介绍你自己。\n' | make inference CHAT_MODEL_PATH=/app/shuwen/model/Qwen3.6-35B-A3B CHAT_MAX_NEW_TOKENS=32
```

| Run | Exit | Input/output tokens | Initialization binding | TTFT | Decode token/s | Peak device-wide VRAM | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| chinese | 0 | 19/31 | 11.2704 s | 21.4959 s | 1.00227 | 13526 MiB | 359460 KiB |
| english | 0 | 25/32 | 10.8127 s | 27.399 s | 1.03796 | 13696 MiB | 359548 KiB |

Chinese generated text: `你好！我是通义千问，由阿里云通义实验室独立开发的大语言模型，致力于成为你聪明、真诚且得力的思考伙伴。` English generation completed at its 32-token limit and was cut off mid-sentence. Full output, command arrays, `/usr/bin/time -v`, and sampled GPU CSV are in the evidence directory. GPU utilization is device-wide, sampled once per second; desktop load and profiler/build activity affect comparisons. Chinese run: mean GPU 32.71%, peak sampled 69%, CPU 74%; English: mean 34.04%, CPU 73%.

Historical 2026-12-04 Chinese sample: TTFT 28.5783 s, 1.43822 decode token/s. This run 21.4959 s and 1.00227 token/s is one sample with different system load and cache state; no speedup or regression attribution follows.

Ten consecutive multi-turn requests and one post-reset request returned exit 0; the test recalled Alice, Paris, green and Rex, and after `/reset` replied it did not know the name. 11 request metric lines were recorded. Early stopping before the token limit was observed; the loop exits on EOS, although individual token IDs were not logged. The empty-input-only run exited 0 and produced no request metrics. Long-duration stability and arbitrary prompts remain unproven.

Long-response test: exit 0; request metrics [{'prompt_tokens': 32, 'generated_tokens': 128, 'prefill_s': 27.7432, 'ttft_s': 27.746, 'decode_s': 136.855, 'tpot_s': 1.0776, 'decode_tokens_per_s': 0.927987, 'peak_rss_kib': 359196}]; generation reached the configured 128-token ceiling and was truncated there. Full text is in `long-response.log`.

## Profiling and optimization

Two identical Chinese requests in one process both exited successfully and generated identical text; TTFTs were 17.3975 s and 16.3379 s, decode speeds 1.03161 and 1.02474 token/s. This is a limited warm-request comparison, not a controlled performance distribution. The actual CUPTI trace of the English request with eight output tokens exited 0. Prefill window 27.116 s: 5,820 expert-sized `pread` calls, 18.31 GB requested and 20.271 s cumulative call time; expert-sized H2D 2.310 s; GPU kernels 5.246 s, including MoE gate/up 3.223 s. Decode window 8.314 s: large `pread` 5.175 s, kernels 1.740 s, expert-sized H2D 0.826 s, CUDA device synchronization API time 0.649 s. Event sums can overlap; `pread` measures requested operations including page-cache hits, not physical disk throughput. Collector was instrumented and CPU work overlapped part of this run.

Three independent processes ran the same 25-token English prompt with an 8-token generation limit and produced identical text. TTFT was 23.0406, 22.7946 and 23.4239 s; decode throughput was 0.803827, 0.929072 and 0.770674 token/s. The desktop GPU, page cache and device clocks were not isolated, so these samples are insufficient to establish a small speedup.

Hypothesis for future validation: pipelining or caching expert reads may reduce I/O stalls; it needs a bounded memory design, fixed-input A/B measurements, numerical comparison and sanitizer coverage. No production change or verified speedup is claimed in this run. Attention, MoE, cache and synchronization observations are in `profile-summary.json`; kernel occupancy and actual DRAM bandwidth were not measured.

## Numerical and memory safety

The freshly run real model probe exited 0; its two-token prefill and decode matched (`max_abs=0`) and it checks bad token, empty-session decode, capacity and insufficient-budget rejection. Independent deterministic BF16 reference exited 0: 40 layers, full-logit max absolute error 0.15625, relative L2 0.009213974587524371, native/reference top-1 20/20, nonfinite count 0. This reference command enforces finite values and matching top-1, but does not enforce an error tolerance for logits or layer outputs. Separate CPU FP64 reference self-consistency tests passed 14/14 across RMSNorm, attention, RoPE, DeltaNet and MoE; they do not compare those individual CUDA subcomponents against the reference. This does not individually prove every requested CUDA subcomponent.

Freshly compiled CUDA layer and stack tests: exit 0; 43/43 passed. They exercise synthetic fixtures and independent references for attention, RoPE, DeltaNet, MoE routing and aggregation, including 40-layer stacking; see `layer-regression.log` and per-suite numerics in the evidence directory.

Compute Sanitizer real-model probe: memcheck exit 0, initcheck exit 0; both logs report zero errors when exit is 0. These cover the probe only. The actual checkpoint binding and tokenizer template tests passed 4/4; preflight tests passed 6/6; the host cache-capacity unit test exited 0.

## Context and acceptance

CLI default and maximum capacity are currently fixed at 2048; configurable capacity is not implemented. Model configuration advertises 262144 positions, which is not a runtime support claim. Token counts below were constructed using the same native tokenizer and CLI framing; only successful end-to-end cases establish support.

| Input tokens | Result |
| ---: | --- |
| 512 | PASS; exit 0; prefill 248.625 s; generated 1 |
| 1024 | PASS; exit 0; prefill 449.859 s; generated 1 |
| 2048 | PASS; exit 0; prefill 914.329 s; generated 1 |
| 4096 | REJECTED; exit 1 |

Each long-context run used `artifact/build/qwen35_native/qwen35_chat /app/shuwen/model/Qwen3.6-35B-A3B 1` with the matching `context-N.input` as standard input. 4096-token input rejection is a bounds check, not 4096-token support. No context length was expanded and no HTTP service was implemented; both require additional validation.

| Gate | Result |
| --- | --- |
| A | PASS metadata checks; full payload hashes not verified |
| B | PASS |
| C | PASS |
| D | PASS |
| E | PARTIAL: 43 synthetic CUDA reference tests pass; real-model logits lack enforced error threshold |
| F | PASS for real-model probe paths only |
| G | PARTIAL: three independent fixed-prompt runs completed, with uncontrolled desktop load and substantial decode variation |
| H | PASS: 512, 1024, 2048 inference and 4096 rejection |
| I | PARTIAL: 43 CUDA layer/stack, 4 binding/template and 6 preflight tests; not complete suite |

All command outputs, raw samples, source-integrity checks, profiling data and run metadata are under `/app/shuwen/neurx/artifact/build/qwen36_phase4b_current_TIXNGQ`. The machine-readable report is `reports/performance/qwen36_phase4b_benchmark.json`.
