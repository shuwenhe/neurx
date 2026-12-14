# Reproduction notes

Run from `/app/shuwen/neurx`; model path `/app/shuwen/model/Qwen3.6-35B-A3B`. The commands below consume the original phase5_6 artifacts without changing them. For experiments whose output directory already exists, use a fresh checkout and output location, adapting the hard-coded paths where necessary; scripts refuse to overwrite their experiment directories where applicable. Do not overwrite prior acceptance evidence.

```bash
sha256sum -c artifact/acceptance/phase5_6/final_code_sha256.txt
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/summarize_existing.py
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/operator_matrix.py
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/merge_cross_layers.py
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/propagation.py
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/router_same_input.py
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/router_tie_analysis.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/verify_expert_hashes.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/summarize_ocr.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/summarize_ocr_high.py
/home/shuwen/.venv/bin/python -m unittest discover -s test/native-construction -p 'test_phase56_position_official.py'
python3 -m unittest discover -s test/native-construction -p 'test_phase56_capture.py'
```

`official_cross_layers.py` injects native inputs into official layers. `native_cross_layers.cu` uses the real checkpoint and official inputs; compile it with the `QWEN35_VISION_SRCS`, `mapped_weight_store.cpp`, `-lcrypto -lcublas`, and `QWEN35_NATIVE_FLAGS` from the repository makefile, then run it with `MODEL official_layer_inputs OUTPUT_DIR`. `official_vision_fp32_bf16_input.py` and `official_attention_fp32_same_input.py` run the official FP32 references.

The exact independent binary build commands are in `token_trace_build_command.txt`, `moe_probe_build_command.txt`, `forced_router_build_command.txt`, `router_cpu_topk_build_command.txt`, and `router_cpu_topk_token_build_command.txt`. Their respective source and output files are in this directory. Native CPU top-k candidate is diagnostic only; no production binary is overwritten. `moe_probe_chat` uses `NEURX_MOE_PROBE_DIR` in addition to the normal capture directory. `forced_router_chat` additionally takes `NEURX_FORCE_ROUTER_DIR`; control routes are `moe_probe_routes` and fixed official IDs are `forced_router_ids`.

The OCR datasets are reproducible with `make_ocr_cases.py`; raw outputs are in `ocr_official`, `ocr_native`, `ocr_official_262144`, and `ocr_native_262144`. The suite scripts use real model weights and the first suite may take an hour or more with CPU disk offload. `native_ocr_high_suite.py` waits for the corresponding official result before each case. Reproduction must not reuse populated experiment directories.

Final production `compute-sanitizer` commands and logs are retained in `../phase5_6/run_final_sanitizers.sh`, `../phase5_6/final_memcheck/`, and `../phase5_6/final_initcheck/`; verified binary/source hashes are in `../phase5_6/final_code_sha256.txt`. The independent candidate binaries were not substituted for the sanitized production binary.
