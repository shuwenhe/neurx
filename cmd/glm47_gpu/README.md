# GLM-4.7 Flash GPU CLI

Build on a CUDA system with nvcc, ICU development libraries, and OpenSSL:

```bash
cmd/glm47_gpu/build.sh /tmp/neurx_glm47_gpu
/tmp/neurx_glm47_gpu /path/to/GLM-4.7-Flash-Q4_K_M.gguf '你好' 32
```

An optional fourth argument supplies a system prompt. The response is written to stdout; stop reason, token counts, KV cache bytes, and total elapsed time go to stderr. The build defaults to `sm_89`; set `NEURX_CUDA_ARCH` for another supported CUDA target.

This experimental path is synchronous, single-sequence, greedy-only, and streams weights from host memory. The prompt and requested maximum generated tokens must fit within a total context of 2048 tokens; the implementation also enforces its KV memory budget. The CLI accepts the same chat template as the CPU CLI. It is not a production serving interface.

Timing is reported on stderr in milliseconds: `template_load_ms` is the CLI's initial GGUF/template open and validation; `setup_before_prefill_ms` is elapsed time from CLI start to the beginning of the first prefill step, including tokenization and GPU setup; `tokenize_ms` includes chat rendering; `prefill_ms` and `decode_ms` sum decoder-step durations; `ttft_ms` is elapsed time to selection of the first token; `total_ms` ends after generation and cleanup. These fields overlap: prefill/decode sums exclude output-head sampling, and setup includes tokenization. Set `NEURX_GPU_TRACE=1` to log each prefill, sample, and decode event and token ID to stderr.

Independent checks (real model runs can take minutes):

```bash
tests/glm47_gpu_phase09/cli_errors.sh /tmp/neurx_glm47_gpu
tests/glm47_gpu_phase09/cli_metrics_test.sh /tmp/neurx_glm47_gpu /path/to/model.gguf
tests/glm47_gpu_phase09/run_parity.sh /path/to/model.gguf
tests/glm47_gpu_phase09/run_lifecycle.sh /path/to/model.gguf 100
tests/glm47_gpu_phase09/context_rejection.sh /tmp/neurx_glm47_gpu /path/to/model.gguf
tests/glm47_gpu_phase08/run_generation.sh /path/to/model.gguf 64
```

The parity and lifecycle tests cover only their stated fixtures. A capacity allocation check does not demonstrate full-length generation. Results and remaining gaps are recorded under `reports/glm47_gpu/PHASE09_*.md`.
