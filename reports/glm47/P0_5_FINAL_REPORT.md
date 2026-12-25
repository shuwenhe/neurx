# P0.5 final report

## Outcome

**PASS, scoped:** NeurX's native CPU path loaded `GLM-4.7-Flash-Q4_K_M.gguf`, processed the requested Chinese question, and autoregressively generated readable Chinese text. A complete answer reached EOS when the request included the additional system message `请用中文在80字以内回答。`; the identical request repeated all 39 generated IDs and the EOS stop. No external inference engine was used. The original question without that system message reached the 64-token limit in its introduction, so a complete no-system answer has not been demonstrated.

> 大语言模型是基于海量文本训练的AI，能理解和生成人类语言。其核心架构Transformer通过“自注意力机制”捕捉词语间的关联，从而精准处理上下文信息。

The successful request had 31 prompt tokens and 39 generated IDs including EOS 154827. Independent publisher-tokenizer checks matched both prompt IDs and decoding, and the serialized prompt matched the checkpoint Jinja template. The first run took 356.80 s and peaked at 12,378,976 KiB RSS; its repeat took 358.21 s and peaked at 12,394,948 KiB. See FIRST_GENERATION_TRACE.md and GENERATION_PERFORMANCE.md for the exact commands, IDs, output, individual forward times, cache allocation and scope of timing measurements.

## Capability status

| Capability | Status | Evidence or limitation |
| --- | --- | --- |
| GGUF vocabulary, ordered merges, text encoding and decoding | PARTIAL | Full vocabulary and merge metadata checked against publisher files; 17 representative tokenizer fixtures match. Unknown/invalid UTF-8 and universal input equivalence remain unproven. See TOKENIZER_RESULTS.md. |
| GLM chat serialization | PARTIAL | 14 text fixtures match the checkpoint Jinja; structured tool declarations/calls and multimodal paths are not implemented. See CHAT_TEMPLATE_RESULTS.md. |
| Greedy, temperature, top-k, top-p and penalties | PARTIAL | Deterministic synthetic unit tests pass; actual generation exercised greedy only. See LOGITS_SAMPLING_RESULTS.md. |
| Native autoregressive generation, KV cache and EOS | PASS | 47-layer model generated the recorded response, with per-request cache and EOS termination; scoped to the tested request. |
| Repeated greedy generation | PASS | Identical complete concise request matched all 39 IDs, answer and stop reason. The no-system run additionally matched a 24-ID prefix. |
| Exact question with no added system message | PARTIAL | Actual 64-token run stopped at the limit in its introduction. |
| Performance and memory | PARTIAL | Per-forward timings and peak RSS measured; first-token latency is estimated from prefill rather than instrumented end to end, and sustained/concurrent behavior is untested. |
| Publisher numerical equivalence | PARTIAL | Existing selected P0.4 numerical checks do not establish complete model parity or correctness across all positions. |
| Server integration preparation | PARTIAL | Design recorded in AUTOREGRESSIVE_GENERATION.md; production serving, streaming, cancellation and concurrent request safety are not validated. |
| Existing Qwen CPU metadata regressions | PASS | Existing 11 stage-1 CPU tests passed; this is not a complete Qwen inference regression. |
| CUDA runtime safety and GPU inference | BLOCKED | Separate existing safety prerequisites remain; this phase is CPU-only. |

## Verification and artifacts

- `cmd/glm47_cpu/build.sh /tmp/neurx_glm47_build_final` exited 0; the resulting binary's SHA-256 matched the generation binary `40f99e0adc2084e12f85137f7b9b64ada1951d6910f237bde17946c1f3e3864d`. The script refuses to overwrite an existing output.
- `python3 tests/glm47/test_tokenizer.py` with the real model and publisher tokenizer reference passed 17 fixtures. `python3 tests/glm47/tokenizer_metadata_reference.py` checked 154,820 normal tokens, 36 added tokens and 321,649 ordered merges. Seven GGUF type-3 entries are publisher non-special tokens and are treated accordingly.
- `python3 tests/glm47/test_chat_template.py` passed 14 fixtures against the actual checkpoint template with Jinja's configured whitespace handling.
- The sampling unit test, GGUF metadata tests, model loader rejection tests, MLA and layer tests passed; see the phase reports for details. The Qwen stage-1 native CPU probe passed 11 tests.
- `python3 tests/glm47/check_generation_repeat.py /tmp/neurx_glm47_generation_concise.txt /tmp/neurx_glm47_generation_concise_repeat.txt` exited 0. Publisher prompt/decode checks for the repeat both exited 0. Raw logs are P05_CONCISE_OUTPUT.txt, P05_CONCISE_TIMING.txt, P05_CONCISE_REPEAT_OUTPUT.txt and P05_CONCISE_REPEAT_TIMING.txt.
- Publisher tokenizer reference SHA-256 `19e773648cb4e65de8660ea6365e10acca112d42a854923df93db4a6f333a82d`; checkpoint chat template SHA-256 `d63ad536c3c81880043e22ec7fd08db42b4d8fb7c89c7138bc562bfa25281375`. Publisher tokenizer and Jinja were used as references only, not for model inference.

Existing production binaries were not overwritten. CUDA execution and unrelated Qwen implementation were not modified for this phase.
