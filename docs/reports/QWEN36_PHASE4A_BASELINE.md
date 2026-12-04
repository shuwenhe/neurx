# Qwen3.6 Phase 4A baseline (2026-12-04)

Status: **PARTIAL**, in progress. Branch `main`, starting HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`; initial `git status --short`, `git diff --stat`, and `git diff --check` were empty. No commit or branch change. Historical results are not counted as this run.

Environment: Linux x86-64 7.0.0-28-generic, Intel i5-12400F, 31 GiB RAM, RTX 4060 Ti 16,380 MiB, NVIDIA driver 580.159.03, nvcc 12.0.140. The checkpoint declares BF16 `qwen3_5_moe`, 40 layers, 26 weight shards. Actual CLI is C++/CUDA; S components exist, but S does not orchestrate this entry point. Vision and MTP are outside this text test.

Commands run from repository root (raw logs in `artifact/build/qwen36_phase4_20261204/`):

```bash
printf '你好，请用一句话介绍你自己。\n' | timeout 240s make inference CHAT_MODEL_PATH=/app/shuwen/model/Qwen3.6-35B-A3B CHAT_MAX_NEW_TOKENS=32
QWEN36_CONVERSATION_TOKEN_PROBE="$PWD/artifact/build/qwen36_phase4_20261204/conversation_token_probe" PYTHONDONTWRITEBYTECODE=1 artifact/reference-env/bin/python -m pytest -q test/native-construction/test_qwen36_checkpoint_binding.py test/native-construction/test_qwen36_conversation_template.py
NEURX_CHAT_MULTITURN=1 timeout 480s make inference CHAT_MODEL_PATH=/app/shuwen/model/Qwen3.6-35B-A3B CHAT_MAX_NEW_TOKENS=8 < artifact/build/qwen36_phase4_20261204/multiturn.txt
artifact/build/qwen35_native/real_model_probe /app/shuwen/model/Qwen3.6-35B-A3B artifact/build/qwen36_phase4_20261204/trace.bin
CUBLAS_WORKSPACE_CONFIG=:4096:8 PYTHONDONTWRITEBYTECODE=1 artifact/reference-env/bin/python test/native-construction/qwen36_real_model_reference.py /app/shuwen/model/Qwen3.6-35B-A3B artifact/build/qwen36_phase4_20261204/trace.bin
```

The tokenizer probe was built with `g++ -std=c++17 -O2 test/native-construction/qwen36_conversation_token_probe.cpp src/runtime/model/bpe_tokenizer.cpp src/runtime/model/json.cpp -licui18n -licuuc -o artifact/build/qwen36_phase4_20261204/conversation_token_probe`. A first pytest invocation without `QWEN36_CONVERSATION_TOKEN_PROBE` failed with KeyError; the configured rerun passed 4 tests. A standalone preflight without `--qwen35-runtime` rejected the architecture because native runtime validation was not supplied; the `make inference` preflight passed.

Single run exited 0: 19 input and 31 generated tokens, prefill 28.5761 s, TTFT 28.5783 s, decode 21.5545 s, TPOT 0.695306 s, 1.43822 token/s, peak RSS 359480 KiB. The tracked session allocation was 12,010,044,192 bytes; sampled device-wide peak was 13,345 MiB, with existing desktop GPU users. One sample is not comparable to the specified 32-token performance target. Sampling began after launch and the peak is not guaranteed to capture initialization. Output was Chinese generated text. The CLI did not log all generated token IDs, so token-by-token validation remains outstanding.

Ten incremental turns and one post-reset question exited 0: answers recalled Alice, Paris, green, and Rex; after `/reset`, it answered that it did not know the name. This is one sample, not general correctness or stability proof. Model probe exited 0 and checks full vocabulary logits finite and two-token prefill/decode consistency (`max_abs=0`), reset, chunk boundary and admission rejection. Independent two-token BF16 reference ran all 40 layers and exited 0: native and reference top-1 ID 20, full-logit relative L2 0.00921397, max absolute error 0.15625, zero nonfinite logits. This limited reference does not establish general numerical equivalence.

Remaining: broader parity, additional EOS and input cases, and the other Phase 4A gates. Long context, performance targets, production stability and HTTP are not established by this baseline.

Additional current-run evidence: `python3 scripts/run_cuda_sanitizer.py --tool memcheck -- artifact/build/qwen35_native/real_model_probe /app/shuwen/model/Qwen3.6-35B-A3B` and the same command with `--tool initcheck`, both bounded by 600 seconds, returned exit 0 with `ERROR SUMMARY: 0 errors`. These checks cover the probe, not all possible requests. A separately built copy of the CLI with only per-token logging ran `printf 'Reply with the single word yes.\n' | artifact/build/qwen36_phase4_20261204/token_trace /app/shuwen/model/Qwen3.6-35B-A3B 16`; it printed ID 9405 (`yes`) followed by EOS ID 248046, exiting 0. The copy and exact build command are in the raw evidence directory.

A current compiler capability probe used `TMPDIR="$PWD/artifact/build/qwen36_phase4_20261204/s_abi_tmp" /app/shuwen/s/bin/s build artifact/build/qwen36_phase4_20261204/libc_labs.s -o artifact/build/qwen36_phase4_20261204/libc_labs`: exit 1, `unresolved external function: main.foreign_labs`. This reproduces the native S-to-C ABI gap on installed S compiler `dev-707737655`; it does not prove all possible seed or IPC approaches impossible. The C++ CLI therefore does not satisfy the requested S orchestration constraint.

The installed seed compatibility path also compiled and ran the libc probe successfully using `S_SOURCE_ROOT=/app/shuwen/s /app/shuwen/s/bin/s_seed ...`; it executes embedded IR through its hosted runtime, and does not establish native S external ABI or a Qwen CUDA bridge. The seed implementation uses a temporary source under `/tmp` despite `TMPDIR`; no S repository files were modified.
