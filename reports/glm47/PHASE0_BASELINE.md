# GLM-4.7 Flash Phase 0 baseline — PARTIAL

Recorded 2026-12-25. HEAD `052de3d54d5ea48db2463f8afc6c416b72941ed0`; `git status --porcelain=v1` was empty before these reports. No production binaries or source were changed. Baseline investigation is not a complete architecture or safety audit.

## Checkpoint inspection — PARTIAL

`python3 reports/glm47/inspect_gguf_baseline.py /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf` exited 0; output: `GGUF_INVENTORY.txt`. This one-off inventory script is not a hardened parser or a correctness test. It parsed the header and directory, not tensor contents, lengths, overlaps, integrity, or tensor/metadata consistency. File: 18,132,721,120 bytes, GGUF v3, 844 tensors, 44 metadata entries. Directory has one file and no shard metadata was observed; completeness has not been independently validated. Type IDs/counts: 0:281, 6:47, 12:470, 14:46; type interpretation and decoding have not been verified. Every recorded tensor name, dimension, type and offset is in the inventory. No general.alignment entry was observed; the default and alignment are not independently validated here.

Metadata calls the architecture `deepseek2`, while the [model publisher's configuration](https://huggingface.co/zai-org/GLM-4.7-Flash/blob/main/config.json) identifies `glm4_moe_lite`. This distinction requires an explicit checkpoint-to-model mapping; neither naming nor Qwen compatibility is proof of execution semantics. Metadata: 47 blocks, hidden 2048, dense FFN 10240, expert FFN 1536, 64 routed experts, 4 used, 1 shared, 20 attention heads, Q low-rank 768, KV low-rank 512, RoPE dimension 64 and base 1,000,000, context 202752, vocabulary 154880. GGUF reports key/value lengths 576/512 and MLA key/value lengths 256/256; these representations must be reconciled with the published architecture, not treated as interchangeable. Token IDs: EOS/pad/unknown 154820, BOS 154822, EOT 154827, EOM 154829. Tokenizer validation remains NOT TESTED.

## Existing path — PARTIAL

`makefile:1665` calls `scripts/check_inference_model.py` and dispatches qwen3_5_moe to the native Qwen executable; preflight expects config.json, tokenizer.json and safetensors. The native gateway (`src/serving/native/openai_gateway.cpp`) directly owns `Qwen35ModelSession`, with admission in `request_scheduler.h`. Qwen uses `src/runtime/model/qwen35_weight_reader.cpp`, `backend/platform/cuda/qwen35_model_session.cu` and corresponding hybrid attention/MoE backends. `src/serving/native/resource_ledger.h` defines the authoritative CUDA ledger; generic S quantization routines were found but no demonstrated Q4_K_M decoding implementation was identified by the scoped search. Existing MoE and tensor components are architecture-specific until verified otherwise. A complete reachable allocation and execution inventory remains outstanding.

`python3 scripts/check_inference_model.py /app/shuwen/model/GLM-4.7-Flash-GGUF --json` exited 1: missing config.json, tokenizer.json and safetensors. This demonstrates the current preflight does not accept this asset; it does not test model execution.

## Resources — PASS for snapshots only

`free -h`: 31 GiB RAM total, 24 GiB available, 8 GiB swap. `df -h /app`: 340 GiB available. `nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv`: RTX 4060 Ti, 16380 MiB total, 14556 MiB free. These are snapshots, not inference peaks.

## Safety gate — BLOCKED

`reports/phase5_runtime_safety/PHASE5_14_4_3_PRODUCTION_ATTENTION_INTEGRATION_REPORT.md` records incomplete production attention transaction ordering, registration-failure ownership, cancellation, destruction and shutdown acceptance; it explicitly marks production acceptance BLOCKED. `PHASE5_14_ATTENTION_KV_LIFECYCLE_REPORT.md` documents earlier untracked attention/KV allocations; later scoped integration must be read alongside it. The existing evidence does not establish the complete safety contract required for a new integrated hybrid path. No fresh full safety validation was run in this task. Resolve and verify the applicable lifecycle prerequisites before integrating GLM GPU work or claiming acceptance. This is a safety gate, not a claim that a CPU-only parser is intrinsically unsafe.
