# Restricted layer execution — PARTIAL

`g++ -std=c++17 -O2 -Wall -Wextra -Werror tests/glm47/layer_single_token_test.cpp src/runtime/model/glm47/layer_cpu.cpp src/runtime/model/glm47/moe_cpu.cpp src/runtime/model/glm47/cpu_backend.cpp src/runtime/model/glm47/q4k.cpp -o /tmp/neurx_glm47_layer_test && /tmp/neurx_glm47_layer_test` exit 0: synthetic attention residual and MoE composition. Initial test compile failed on absent implementation; it was not a numerical red test.

`g++ -std=c++17 -O2 -Wall -Wextra -Werror tests/glm47/layer_real_probe.cpp src/runtime/model/glm47/gguf_reader.cpp src/runtime/model/glm47/layer_cpu.cpp src/runtime/model/glm47/moe_cpu.cpp src/runtime/model/glm47/cpu_backend.cpp src/runtime/model/glm47/q4k.cpp -o /tmp/neurx_glm47_layer_real` exit 0. `/usr/bin/time -f 'elapsed=%e peak_rss_kib=%M exit=%x' /tmp/neurx_glm47_layer_real /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf 1 > /tmp/neurx_glm47_layer1.txt` exit 0; 0.26 s, peak RSS 52896 KiB. A second execution took 0.19 s, 52924 KiB; `cmp` of the two traces exit 0. These are hot-cache single-request measurements, not model-wide memory or performance.

`python3 tests/glm47/layer_reference.py /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf 1 /tmp/neurx_glm47_layer1.txt` exit 0, selected experts [46,36,1,19]. Independent float64 arithmetic comparison:

| Intermediate | Max absolute error | Relative L2 error |
|---|---:|---:|
| input norm | 1.18450372e-08 | 3.72961571e-08 |
| KV-A projection | 2.13428501e-06 | 8.92045795e-07 |
| attention output | 1.3376891e-07 | 1.71073753e-06 |
| attention residual | 1.33735591e-07 | 1.71583136e-06 |
| FFN norm | 8.9433084e-07 | 1.73565418e-06 |
| MoE output | 9.00555372e-08 | 2.13487762e-06 |
| final residual | 1.73117404e-07 | 1.80582522e-06 |

Assertions used max absolute error <0.003 and relative L2 <0.0001. Full native trace is `P0_3_LAYER1_TRACE.txt`. Embedding row 0 is supplied directly as a deterministic activation, not as a verified preceding layer state. This is a **single-visible-token attention reduction**: no Q/K, RoPE, multi-token context, KV cache, or full MLA were executed, and normalization epsilon depends on an unverified version-specific choice. The full Transformer Layer acceptance remains NOT TESTED; no multi-layer forward or logits were attempted.

Qwen CPU regression: `g++ -std=c++17 -O2 -Wall -Wextra -Werror test/native-construction/qwen35_stage1_probe.cpp src/runtime/model/hybrid_config.cpp src/runtime/model/mapped_weight_store.cpp src/runtime/model/architecture_registry.cpp -lcrypto -o /tmp/neurx_glm47_qwen_stage1_p03 && QWEN35_STAGE1_PROBE=/tmp/neurx_glm47_qwen_stage1_p03 python3 test/native-construction/test_qwen35_stage1.py` exit 0, 11 tests; not the full Qwen inference suite.
