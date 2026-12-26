# Phase 0.9 performance

## Reproducible baseline

See `PHASE09_BASELINE.md` for exact environment, model and binary hashes, command, token IDs, output and raw sampled system-wide GPU utilization/memory. On the 31-prompt/39-generated token acceptance, test-program TTFT was 44,061.9 ms; prefill decoder steps summed to 43,710.91 ms; 38 decode steps summed to 62,514.77 ms, or 1,645.13 ms/step (0.608 decoder steps/s). Total wall time was 108.43 s including program setup and teardown. The sums do not include the output-head work between steps. The first token has no decode step, and the EOS token stops generation.

The 200 ms `nvidia-smi` samples peaked at 943 MiB system-wide, including other desktop processes. Mean sampled utilization was 58.2% across compilation and execution. These are not precise process-attributable GPU peaks or kernel occupancy/bandwidth metrics.

## Instrumented CLI check

`NEURX_GPU_TRACE=1 /tmp/neurx_phase09/cli_metrics "$MODEL" Hi 2 'Answer in English.'` yielded `template_load_ms=3.78623`, `setup_before_prefill_ms=207.074`, `tokenize_ms=1.34133`, `prefill_ms=14858.1`, `ttft_ms=15113.4`, `decode_ms=1416.17`, `total_ms=16667.9`. These figures are one different, short request and are not directly comparable with the acceptance run. The fields overlap as described in the README; no independent complete model-loading duration is measured because initialization and mapped-page demand are interleaved.

No inference speed optimization was applied and no speedup is claimed. Inspection identifies per-layer temporary allocation, repeated weight packing and uploads, event waits and host router readback as candidates; their individual costs, bandwidth, occupancy, transfer totals and memory tradeoffs have not been measured. A safe next experiment should profile and cache a bounded set of immutable weights, preserve ledger lifetime and compare identical prompt IDs, generated IDs, stop, wall times and peak VRAM against this baseline.
