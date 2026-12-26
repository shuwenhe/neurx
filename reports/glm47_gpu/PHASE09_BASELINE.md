# Phase 0.9 baseline (2026-12-26)

Before Phase 0.9 code changes: HEAD `2232252695703275277ffcb4bcf063dcc0152fe2`. The complete preexisting working tree is recorded in `PHASE09_BASELINE_STATUS.txt`; importantly, GPU source and reports were already untracked. No historical reports were overwritten.

Model: `/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf`, 18,132,721,120 bytes, SHA-256 `a53ccc46b2a48e4b29b97f1d5828902a9d8701e74c3f7c2f5331c136b66c728b`. Baseline CLI built with `cmd/glm47_gpu/build.sh /tmp/neurx_phase09/baseline_cli`; SHA-256 `359fde234c81d8cb4e441e94f976d178504a74bd37dedc7526f551f396ceba0c`. GPU: RTX 4060 Ti 16,380 MiB, driver 580.196.07; nvcc 12.0.140.

Run `tests/glm47_gpu_phase08/run_generation.sh /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf 64`. Full output and binary hash: `PHASE09_BASELINE_ACCEPTANCE.log`. It exited 0, matching all 31 prompt and 39 generated IDs against the recorded CPU reference, stopping at EOS. The log includes every ID and the decoded text. It measures 43,710.91 ms cumulative prefill steps; first sample at 44,061.9 ms from test program start; 38 decode steps totaling 62,514.77 ms, mean 1,645.13 ms (0.608 steps/s); total 108.43 s. Timing includes output head separately from the per-step decode sum. Test program startup excludes compile, includes model setup. Process peak RSS 12,352,788 KiB.

During the run `nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 200` sampled system-wide GPU usage: peak 943 MiB, mean utilization 58.2% across 648 samples including compilation/startup. This includes other desktop processes, can miss transient peaks, and is not a per-process allocation peak. Raw samples: `PHASE09_BASELINE_GPU_SAMPLES.csv`.
