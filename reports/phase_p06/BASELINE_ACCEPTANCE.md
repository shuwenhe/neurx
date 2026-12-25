# P0.6 Native CPU Baseline Acceptance

## Result: PASS (scoped to the exact 64-token request)

The result below is a complete process transcript for the requested acceptance run. It
is not a claim that the semantic answer completed: the model stopped at the configured
64-token limit before EOS.

## Immutable inputs

- Checkpoint: `/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf`
- Checkpoint SHA-256: `a53ccc46b2a48e4b29b97f1d5828902a9d8701e74c3f7c2f5331c136b66c728b`
- Prompt: `请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。`
- Runtime: native NeurX GLM47 CPU path, greedy sampling
- Base source commit: `e7d91e4ec8b0a1e56b7d2594cf6f52e325192fd7`
- Baseline binary SHA-256: `40f99e0adc2084e12f85137f7b9b64ada1951d6910f237bde17946c1f3e3864d`
- Build: `cmd/glm47_cpu/build.sh /tmp/neurx_glm47_p06_baseline`
- Compiler: GCC 11.5.0, C++17, `-O2 -Wall -Wextra -Werror`

## Complete generated token IDs

```text
103974,99088,126686,108125,99088,103997,108534,1773,99917,99567,3837,334,98324,100132,100484,9904,4086,44,7552,334,101269,104668,99788,107151,2073,99047,99516,98567,33428,98396,3070,46078,334,107974,98316,126412,100861,99516,108205,2073,106244,95525,101534,113440,98363,118162,105586,109865,98353,100774,5122,104689,98324,100132,100484,3837,99073,61939,101269,99273,100932,3407,44107,14364
```

Prompt IDs:

```text
154822,154824,154827,98964,98340,102169,100774,104689,98324,100132,100484,3837,99073,61939,100694,99277,98538,102142,1773,154828,154842
```

## Complete decoded output

> 这是一个非常宏大但也非常有趣的话题。简单来说，**大语言模型（LLM）** 是人工智能领域的一次“核聚变”，而 **Transformer** 则是引爆这次聚变的“引擎”。
>
> 下面我将分两部分为你通俗地解释：什么是大语言模型，以及 Transformer 是如何工作的。
>
> ---
>
> ###

**Stopping reason: `max_tokens`. EOS was not reached.**

## Measurements

| Run | Initialization | Tokenization | Prefill | Decode (63 forwards) | TTFT from process start | Wall | CPU | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline 1 | 159.093 ms | 1.121 ms | 108.687 s | 326.136 s | 108.847 s | 435.95 s | 99% | 12,595,712 KiB (12.013 GiB) |
| baseline 2 | 99.327 ms | 1.318 ms | 107.794 s | 322.659 s | 107.895 s | 431.52 s | 99% | 12,822,876 KiB (12.230 GiB) |

The final generated token is sampled but not forwarded, which is why 64 generated
IDs correspond to 63 decode forwards. TTFT is initialization + render/tokenize +
all prefill forwards; sampling overhead is below the recorded millisecond precision.

## Determinism and prior-run comparison

- The two P0.6 runs matched all prompt IDs, all 64 generated IDs, decoded output and
  `max_tokens` stopping reason.
- The first 24 IDs match the prior corrected 24-token acceptance run exactly.
- The permanent checker is `tests/glm47/check_p06_acceptance.py`.
- Independent publisher-tokenizer prompt, decode and chat-template checks passed.

## Status

| Requirement | Status |
| --- | --- |
| Exact checkpoint and native CPU runtime | PASS |
| Greedy generation of 64 tokens | PASS |
| Complete IDs and decoded text recorded | PASS |
| Exact stopping reason | PASS (`max_tokens`) |
| Loading/prefill/TTFT/decode/wall/RSS/CPU | PASS |
| First 24 IDs versus prior run | PASS |
| Repeat determinism | PASS |
| Semantically complete explanation / EOS | NOT TESTED at this length; not claimed |

