# GPU component revalidation

**PASS, scoped.** Starting Git commit `22322526` (`fix:neurx`); the pre-existing phase 0.2 files and changes were uncommitted and were preserved. GPU: NVIDIA RTX 4060 Ti, 16,380 MiB total; driver 580.196.07; CUDA driver capability 13.0; nvcc 12.0.140. `tests/glm47_gpu_phase02/run_tests.sh /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf` exited 0.

The rerun's real-weight Q4_K, Q6_K and Q5_0 full representative matrix dequantization errors were zero; maximum matrix error was 2.5034e-6. The acceptance-prompt first-token GPU embedding → RMSNorm → query chain errors were 0, 0, 2.90573e-7. Cache tests passed for two layers and three positions, cross-stream dependencies and an injected group-event-record failure. These are bounded component checks and do not establish full inference, general numerical equivalence, or complete runtime safety. Full prior details remain in `reports/glm47_gpu_phase02/`.
