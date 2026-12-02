# Qwen3.6 native CUDA performance phase 1

**Goal** Preserve the existing main worktree and native numerical behavior while reducing expert weight reads and transfers.

- Capture an uninstrumented 32-token baseline through make and preserve its executable. Profile a separate 30-token prefill and 7 decode steps with CUPTI, timed checkpoint reads and GPU sampling.
- Add a regression to the real layer probe that checks shared expert uploads across rows and bit-identical output. Dispatch prefill jobs by expert while preserving ascending expert ID for each token. Keep trace and legacy dispatch behavior.
- Add a regression for immutable decode weight reuse and eviction. Add optional budgeted per-layer CUDA storage. Bound admission in the model session and track the allocations. Exercise the production cache in the model probe and sanitizer.
- Compare matched uninstrumented runs, GPU memory and CUPTI operator times. Run the existing 95 regressions, real layer and model probes, the pinned BF16 reference, and both sanitizer tools. Save the results in a performance report with remaining measurement limitations.
