# P0.5.3 final report

## Status

| Capability | Status | Evidence and scope |
| --- | --- | --- |
| Concise standalone repeat | PASS | Both runs match 31 prompt IDs, 39 generated IDs, terminal EOS at index 38, decoded output and stop reason; see GENERATION_REPRODUCIBILITY.md. The 80-character system instruction was present in both. |
| User-only acceptance question | PARTIAL | Original 64-token standalone response was truncated; server JSON and SSE both match its first standalone token with max_tokens=1. |
| Tokenizer, detokenizer, control classification | PARTIAL | 17 reference fixtures and full vocabulary/merge inventory passed, including seven publisher non-special exceptions; arbitrary invalid UTF-8 and broad equivalence untested. |
| Chat template | PARTIAL | 14 checkpoint-Jinja text fixtures pass; serving supports string system/user/assistant roles, no structured tools or multimodal input. |
| Greedy, temperature, top-p | PARTIAL | Native synthetic sampler tests pass; real server comparison uses greedy. Stochastic server output not validated. |
| KV cache | PARTIAL | Per-request cache and bounded capacity, selected prior numerical checks, running cancellation and queued isolation; long context and simultaneous active model execution untested. |
| Existing HTTP gateway integration | PARTIAL | Isolated CPU-only build selects one configured served model and handles chat; no dynamic multi-model registry or production deployment. |
| Streaming SSE | PARTIAL | Real one-token SSE matches standalone; UTF-8 boundary unit tests pass; full multi-token stream and slow/disconnecting-client races not verified. |
| Cancellation and isolation | PARTIAL | Queued cancellation verified. Active cancellation and recovery are covered by the full follow-up test documented below. Cancellation is observed between complete token forwards, not within a forward. |
| Performance | PARTIAL | Client SSE TTFT, first-token JSON wall time and peak RSS measured; standalone decode TPS and KV payload recorded. Execution is serialized; no parallel throughput or controlled long-duration memory measurement. |
| Qwen | PARTIAL | 11 existing CPU metadata tests passed and the non-GLM gateway source passed C++ syntax checking. Full Qwen serving/inference regressions were not run. |
| Publisher model numerical parity | PARTIAL | Earlier selected reference checks do not prove full parity over all positions. |
| CUDA safety and GPU inference | BLOCKED | Kept separate; no CUDA execution or safety-contract change in the GLM build. |

See OPENAI_API_INTEGRATION_RESULTS.md, GENERATION_REPRODUCIBILITY.md, NEURX_GLM47_SERVING_DESIGN.md and GENERATION_PERFORMANCE.md for commands, results and limitations. No external inference engine was used. The publisher tokenizer was used as an independent text-processing reference only.

## Verification commands

- `python3 tests/glm47/test_exact_reproducibility.py` and `python3 tests/glm47/check_generation_exact.py reports/glm47/P05_CONCISE_OUTPUT.txt reports/glm47/P05_CONCISE_REPEAT_OUTPUT.txt` — exit 0.
- `python3 tests/glm47/test_tokenizer.py MODEL /tmp/neurx_glm47_publisher_tokenizer.json` — exit 0, 17 fixtures. `python3 tests/glm47/tokenizer_metadata_reference.py MODEL /tmp/neurx_glm47_publisher_tokenizer.json` — exit 0, vocabulary and merges. MODEL denotes the full checkpoint path in the API report.
- `python3 tests/glm47/test_chat_template.py /tmp/neurx_glm47_template.jinja` — exit 0, 14 fixtures. `/tmp/neurx_glm47_sampling_final` — exit 0. Prompt and generated decoding reference checks — exit 0; see GENERATION_REPRODUCIBILITY.md for full commands.
- `python3 tests/glm47/test_metadata.py`, `/tmp/neurx_glm47_cpu_test`, `/tmp/neurx_glm47_mla_test`, `/tmp/neurx_glm47_layer_mla_test`, `/tmp/neurx_glm47_model_test MODEL` and `/tmp/neurx_glm47_q4k_test` — exit 0. An initial invocation of `/tmp/neurx_glm47_session_test` omitted its required model argument and exited 2; no cache success is claimed from that invocation.
- `QWEN35_STAGE1_PROBE=/tmp/neurx_glm47_qwen_p05 python3 test/native-construction/test_qwen35_stage1.py` — exit 0, 11 tests. `g++ -std=c++17 -fsyntax-only src/serving/native/openai_gateway.cpp` — exit 0 on the non-GLM path.
- `python3 tests/glm47/test_gateway_cpu.py /tmp/neurx_glm47_gateway_p053c MODEL` — exit 0. `python3 tests/glm47/test_gateway_real.py /tmp/neurx_glm47_gateway_p053b MODEL /tmp/neurx_glm47_gateway_p053_result.json` — exit 0. See OPENAI_API_INTEGRATION_RESULTS.md for full paths and measured results.
