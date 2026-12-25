# P0.6 CPU Performance Profile

## Result: PASS for controlled profile; memory-bandwidth counters BLOCKED

## Hardware and build

- Intel Core i5-12400F, 6 physical / 12 logical CPUs, one NUMA node
- AVX, AVX2, FMA and AVX-VNNI present; AVX-512 absent
- L1d 288 KiB, L2 7.5 MiB, L3 18 MiB
- 32 GiB host memory (31 GiB reported as usable)
- GCC 11.5.0, glibc 2.39
- `g++ -std=c++17 -O2 -Wall -Wextra -Werror`
- CPU path remains single-request, single-threaded in the measured model forward.

## Reproducible baseline observations

| Prompt | Generated | Prefill | Decode forwards | Decode TPS | Wall | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 21-token acceptance | 24 | 109.596 s | 23 | 0.193 | 229.44 s | Existing P0.5 run; shared-host observation |
| 21-token acceptance | 64 | 108.687 s | 63 | 0.1962 | 435.95 s | P0.6 controlled run 1 |
| 21-token acceptance | 64 | 107.794 s | 63 | 0.1984 | 431.52 s | P0.6 controlled repeat |
| 31-token concise prompt | 39 | 159.754 s | 38 | 0.1936 | 356.80 s | P0.5 EOS run; same host |

The complete P0.6 baseline had 1.121 ms tokenization, 108.847 s process-start
TTFT, 5.177 s average decode-forward latency, 99% CPU, and 12.013 GiB peak RSS.

## Profile evidence

A `gprof` instrumented real one-token full forward sampled:

```text
34.71% decode_q4_k
33.96% quant_matvec
29.08% decode_q6_k
 1.13% decode_q5_0
```

The non-profiled full forward trace was 5.903–5.949 s and the output projection
was about 0.848–0.993 s. This proves that dequantization and quantized matvec,
not tokenizer work or attention scores, dominate CPU time.

Additional layer evidence:

- Dense layer 0: 323.317 ms in the baseline trace.
- The 46 MoE layers ranged from about 75 to 308 ms, with Q4_K/Q6_K matvecs
  dominating; routing, RoPE and softmax are small in `gprof`.
- `gprof` showed 10.9 million Q4_K block decodes and 2.67 million Q6_K block
  decodes per full-token forward.

## Optimized profile

After fused Q4_K AVX2:

```text
45.67% decode_q6_k
35.82% q4_k_block_dot_avx2
13.73% quant_matvec
 2.39% decode_q5_0
```

Three real full-forward measurements were 3.53, 3.66 and 3.47 seconds.
The remaining evidence-supported next hotspot is Q6_K's
decode-to-temporary-then-dot pattern.

## Bottleneck assessment

| Candidate | Evidence and status |
| --- | --- |
| Scalar quantized matvec | Confirmed primary hotspot |
| Weight memory access / temporary decode buffer | Confirmed; Q4_K fixed in this phase |
| Allocation | Not significant in full-forward profile |
| Attention/KV access | Measured below dominant matvec cost for tested short contexts |
| Thread scheduling | CPU remained 99%, so one core only; threading is future work |
| Tokenizer | 1.1–1.3 ms, not material |
| Memory bandwidth | BLOCKED: `perf_event_paranoid=4`, no hardware counters |

## Reproduction

```bash
g++ -std=c++17 -O2 -g -pg -Wall -Wextra -Werror \
  tests/glm47/full_forward_probe.cpp \
  src/runtime/model/glm47/model_cpu.cpp src/runtime/model/glm47/gguf_reader.cpp \
  src/runtime/model/glm47/layer_mla.cpp src/runtime/model/glm47/mla_cpu.cpp \
  src/runtime/model/glm47/moe_cpu.cpp src/runtime/model/glm47/cpu_backend.cpp \
  src/runtime/model/glm47/q4k.cpp -o /tmp/neurx_p06_gprof
GMON_OUT_PREFIX=/tmp/neurx_p06_gmon /tmp/neurx_p06_gprof MODEL.gguf
gprof /tmp/neurx_p06_gprof /tmp/neurx_p06_gmon* > /tmp/profile.txt
```

