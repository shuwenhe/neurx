# Qwen3.6 Phase 4 验收

状态：**PARTIAL**。更新：2026-12-03T09:45:23+00:00。

- 代码审计与 tokenizer：PASS；超限实测 6 项，合法边界实测 4 项，详见边界报告。
- 长 prefill profiling：PARTIAL；allocator 分类：PARTIAL。
- 多 token decode：NOT TESTED；稳定性：NOT TESTED。
- 证据支持的优化、独立 reference 前后对比、sanitizer：NOT TESTED。不得将历史实验当作本轮。
- 原始数据和命令：`artifact/build/qwen36_phase4_20261203_arSx8J/`。


## 2026-12-04 current run

HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`; initial branch `main` and clean worktree. The earlier section above remains historical. Environment, exact commands and detailed measurements are in [Phase 4A](QWEN36_PHASE4A_BASELINE.md); raw evidence is in `artifact/build/qwen36_phase4_20261204/`.

| Capability | Status | Current evidence / limitation |
|---|---|---|
| Real model inference and numerical correctness | PARTIAL | One Chinese single-turn and 10-turn sample exit 0; two-token independent BF16 top-1 equal, relative L2 0.00921; broader parity not established. |
| EOS and tokenizer | PARTIAL | EOS 248046 and output ID 9405 observed in one run; native template and checkpoint tests 4/4; general input coverage incomplete. |
| Context | NOT RUN | CLI remains fixed at 2048; longer-context implementation and matrix not done. [Audit](QWEN36_PHASE4B_CONTEXT.md). |
| Performance | PARTIAL | One 19-input / 31-output run: TTFT 28.5783 s, decode 1.43822 token/s. Not equivalent to the target scenario; no profiling or A/B optimization. |
| Stability | PARTIAL | Ten turns and one reset passed; 50 turns and extended stability not run. |
| CUDA memory safety | PARTIAL | Real-model probe memcheck and initcheck report zero errors; this is a bounded test, not universal safety. |
| S-native orchestration | FAIL | Existing inference entry is C++/CUDA; installed native S compiler rejects minimal external libc call. Hosted seed succeeds but is not proof of native ABI or integration. |
| HTTP serving | NOT RUN | No implementation or service validation in this run. |

No production inference code was modified. The Phase 4 objective remains incomplete. See [profiling](QWEN36_PHASE4C_PROFILING.md), [optimization](QWEN36_PHASE4D_OPTIMIZATION.md), [stability](QWEN36_PHASE4E_STABILITY.md), [HTTP](QWEN36_PHASE4F_HTTP_SERVICE.md), and `reports/performance/qwen36_phase4_benchmark.json`. Native S external-call support requires investigation or an alternative compliant bridge; modification of the separate S repository is outside the authorized filesystem scope.
