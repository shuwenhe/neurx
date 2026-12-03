# Qwen3.6 上下文边界验收

状态：**PARTIAL**。更新：2026-12-03T09:45:23+00:00。输入由 NeurX 原生 tokenizer 验证，数据在 `artifact/build/qwen36_phase4_20261203_arSx8J/`。

## 代码审计

- CLI 创建 2048 位置 session，并以 `past + input + max_output - 1 <= 2048` 预检查最大输出；EOS 即使可能提前结束也不会改变事前准入。
- prefill 分块遍历全部输入；第一个输出来自 prefill logits，后续输出需要把上一个 token 送入 decode。最后输出 token 留在 pending，可能在下一轮被消费。
- Attention 的 FP32 K/V 按整个容量预分配，随计算位置增加逻辑使用；DeltaNet 的 recurrence state 与卷积 history 尺寸固定。该路径无静默截断；超限在推理前以异常和非零退出。模型配置中的 262144 并非当前 CLI 容量。

## 实测

| 输入 | 最大输出 | 实际输入 | 实际输出 | prefill 秒 | 退出码 | 结果 |
|---:|---:|---:|---:|---:|---:|---|
| 2049 | 1 | 2049（独立 tokenizer） | — | — | 1 | PASS |
| 2049 | 2 | 2049（独立 tokenizer） | — | — | 1 | PASS |
| 2049 | 4 | 2049（独立 tokenizer） | — | — | 1 | PASS |
| 2048 | 2 | 2048（独立 tokenizer） | — | — | 1 | PASS |
| 2048 | 4 | 2048（独立 tokenizer） | — | — | 1 | PASS |
| 2047 | 4 | 2047（独立 tokenizer） | — | — | 1 | PASS |
| 2048 | 1 | 2048 | 1 | 1401.48 | 0 | PASS |
| 2047 | 1 | 2047 | 1 | 1521.33 | 0 | PASS |
| 2047 | 2 | 2047 | 2 | 1526.66 | 0 | PASS |
| 1900 | 2 | 1900 | 2 | 1379.54 | 0 | PASS |

命令：`artifact/build/qwen36_long_context_gpu/run_20261203_K9stA8/build/qwen35_chat MODEL MAX_OUTPUT < prompt`；每次日志、UTC 起止、退出码在 `boundary_logs/` 和 `boundary_results.csv`。首个长请求期间曾有低优先级编译，耗时不能作为无干扰性能基准。Cache 的实际配置见每次日志中的 TRACE_CACHE。

以上原始 CLI 在完成时报告输入 token 数，但没有直接打印 session 位置数；计算位置按代码推断，不能标记为直接实测。后续 `qwen35_length_probe` 在 decode 阶段单独复测 2048+1 和 2047+1 并记录实际 session 长度。当前尚未完成的组合为 NOT TESTED。
