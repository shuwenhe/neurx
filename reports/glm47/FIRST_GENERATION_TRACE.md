# First actual generation — PASS for real readable output; PARTIAL response

Prompt: `请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。`

Model: `/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf`; native NeurX CPU, no external inference runtime. Thinking disabled. The exact serialized prompt was `[gMASK]<sop><|user|>请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。<|assistant|></think>`.

Prompt IDs (21): `154822,154824,154827,98964,98340,102169,100774,104689,98324,100132,100484,3837,99073,61939,100694,99277,98538,102142,1773,154828,154842`.

Corrected-binary run generated 64 IDs: `103974,99088,126686,108125,99088,103997,108534,1773,99917,99567,3837,334,98324,100132,100484,9904,4086,44,7552,334,101269,104668,99788,107151,2073,99047,99516,98567,33428,98396,3070,46078,334,107974,98316,126412,100861,99516,108205,2073,106244,95525,101534,113440,98363,118162,105586,109865,98353,100774,5122,104689,98324,100132,100484,3837,99073,61939,101269,99273,100932,3407,44107,14364`.

Actual decoded text:

> 这是一个非常宏大但也非常有趣的话题。简单来说，**大语言模型（LLM）** 是人工智能领域的一次“核聚变”，而 **Transformer** 则是引爆这次聚变的“引擎”。
>
> 下面我将分两部分为你通俗地解释：什么是大语言模型，以及 Transformer 是如何工作的。
>
> ---
>
> ###

Stop: `max_tokens`, not EOS; this is **truncated at the start of an explanation** and does not satisfy a complete-answer claim. Exact output and every forward latency: P05_LONG_OUTPUT.txt and P05_LONG_TIMING.txt. Runtime command was `/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M exit=%x' /tmp/neurx_glm47_generate_p05 /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf '请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。' 64`, exit 0. Binary SHA-256 `c0bf88288becd53b131465e395c8e091314a316d5b68a5f1c5b753adf1dbf4ba`.

Independent prompt check `python3 tests/glm47/check_prompt_reference.py /tmp/neurx_glm47_generation_fixed.txt /tmp/neurx_glm47_template.jinja /tmp/neurx_glm47_publisher_tokenizer.json` exit 0: rendered string and all 21 IDs matched checkpoint Jinja and publisher tokenizer. A second corrected-binary run with the same prompt and 24-token limit exited 0; `python3 tests/glm47/check_generation_repeat.py /tmp/neurx_glm47_generation_fixed.txt /tmp/neurx_glm47_generation_repeat.txt` exit 0, all 24 IDs matched the longer run's prefix. This proves only that prefix, not the remaining 40 IDs. The initial pre-correction 24-token run also returned the same IDs, but is not used as the corrected-binary reproducibility claim.

Model forward numerical caveats from P0.4 apply: selected layer/logit checks do not establish publisher-model semantic parity over all positions. EOS termination and full-length answer remain NOT TESTED in this no-system run.

`python3 tests/glm47/check_generated_decode.py /tmp/neurx_glm47_generation_fixed.txt /tmp/neurx_glm47_publisher_tokenizer.json` exit 0: all 64 recorded IDs decode to the quoted text under the independent publisher tokenizer with special tokens skipped.

## Complete concise response with an added system instruction — PASS scoped

The exact same user question was run with the additional system message `请用中文在80字以内回答。` and thinking disabled. Command:

`/usr/bin/time -f 'elapsed_s=%e peak_rss_kib=%M exit=%x' /tmp/neurx_glm47_generate_system /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf '请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。' 64 '请用中文在80字以内回答。'` — exit 0. Binary SHA-256 `40f99e0adc2084e12f85137f7b9b64ada1951d6910f237bde17946c1f3e3864d`.

Actual decoded output (76 Unicode code points):

> 大语言模型是基于海量文本训练的AI，能理解和生成人类语言。其核心架构Transformer通过“自注意力机制”捕捉词语间的关联，从而精准处理上下文信息。

31 prompt IDs: `154822,154824,154826,98964,98340,102169,98319,99695,98845,108706,99770,1773,154827,98964,98340,102169,100774,104689,98324,100132,100484,3837,99073,61939,100694,99277,98538,102142,1773,154828,154842`.

39 generated IDs including terminal EOS: `98324,100132,100484,117220,122688,103231,100597,98314,15457,3837,98342,113390,103703,100368,100132,1773,98413,100310,105263,46078,98823,2073,98356,107281,100194,854,110834,106559,102370,103609,3837,100226,102800,99343,102090,98400,98870,1773,154827`. Stop reason `eos`, with ID 154827 (`<|user|>`), one of the model's configured end IDs. The terminal marker is skipped in the displayed text.

`python3 tests/glm47/check_prompt_reference.py /tmp/neurx_glm47_generation_concise.txt /tmp/neurx_glm47_template.jinja /tmp/neurx_glm47_publisher_tokenizer.json` exit 0: checkpoint Jinja serialization and all 31 prompt IDs matched. `python3 tests/glm47/check_generated_decode.py /tmp/neurx_glm47_generation_concise.txt /tmp/neurx_glm47_publisher_tokenizer.json` exit 0: all 39 generated IDs decode to the recorded text. Full output and per-forward logs: P05_CONCISE_OUTPUT.txt, P05_CONCISE_TIMING.txt. This is real native inference, not a comparison against publisher inference, and uses the explicitly added system instruction.

A second run used the identical binary, system message, user question and 64-token limit; it exited 0 with EOS and the same complete answer. `python3 tests/glm47/check_generation_repeat.py /tmp/neurx_glm47_generation_concise.txt /tmp/neurx_glm47_generation_concise_repeat.txt` exited 0: all 39 generated IDs, full decoded text, prompt and stop reason matched. Independent prompt and decode checks were repeated against publisher tokenizer metadata and checkpoint Jinja, both exit 0. The full second trace and timings are P05_CONCISE_REPEAT_OUTPUT.txt and P05_CONCISE_REPEAT_TIMING.txt. This demonstrates repeatability for this request and configuration, not all requests.
