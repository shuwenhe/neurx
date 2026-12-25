# CPU sampling — PARTIAL

`sampling.{h,cpp}` implements finite-parameter validation, deterministic greedy selection, temperature, top-k, top-p, sign-aware repetition penalty, frequency penalty and seeded `mt19937_64` draws. Ties are resolved by lowest token ID; temperature zero selects greedy. Generation masks unused vocabulary rows and publisher-special control IDs except EOS 154820, 154827 and 154829; the seven publisher non-special IDs whose GGUF type is control are permitted. The concrete test request uses greedy sampling, no penalties.

`g++ -std=c++17 -O2 -Wall -Wextra -Werror tests/glm47/sampling_test.cpp src/runtime/model/glm47/sampling.cpp -o /tmp/neurx_glm47_sampling_test && /tmp/neurx_glm47_sampling_test` exit 0: filtering, positive/negative repetition penalty, frequency penalty, seed repeatability with multiple distinct outcomes, nucleus restriction and invalid parameter rejection. No broad statistical distribution or cross-library random-sequence equivalence has been established.

`/tmp/neurx_glm47_generate_p05 /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf test 0` exited 1 with `invalid generation request` before forward. EOS behavior is implemented but no actual EOS termination was established by that test; see first-generation trace for observed stop reason.

The actual concise request subsequently stopped on EOS ID 154827 and the identical repeat also stopped on EOS with all 39 generated IDs equal; see FIRST_GENERATION_TRACE.md. Other real-request sampling configurations remain untested.
