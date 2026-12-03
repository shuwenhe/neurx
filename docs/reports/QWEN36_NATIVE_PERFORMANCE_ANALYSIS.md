# Qwen3.6 原生性能分析（2026-12-03）

状态：**PARTIAL**。本轮基线 CUPTI + `pread` 插桩运行 30 输入 token 和 8 输出 token，退出 0，原始 CSV、日志、摘要保存在 `artifact/build/qwen36_baseline_20261203_091807/profile*`。阶段窗口和操作可能重叠，不能直接求和；它是插桩运行，不是无插桩基准。

| 指标 | Prefill | Decode 7 步 |
|---|---:|---:|
| 阶段窗口 | 18.777 s | 5.547 s |
| 大块 pread 时间 / 字节 | 10.925 s / 20.139 GB | 2.764 s / 8.085 GB |
| H2D 时间 / 字节 | 2.244 s / 20.189 GB | 0.828 s / 8.096 GB |
| CUDA kernels 总时间 | 6.164 s | 1.704 s |
| expert gate/up kernel | 3.808 s，9600 次 | 0.868 s，2240 次 |
| router kernel | 0.008 s | 0.055 s |
| 主机 router 窗口 | 0.0136 s | 0.00387 s |
| GQA kernel | 0.022 s | 0.037 s |
| CUDA launch API | 0.349 s | 0.096 s |

**PASS（此采样范围）**：权重读取/H2D 和 expert gate/up 是显著成本，已有 grouped prefill 和 16 槽解码专家缓存。Router Top-K 在 CPU；每专家同步上传，存在同步和拷贝。RMSNorm、RoPE、Attention、DeltaNet、MoE 在本轮 trace 中有对应 kernel；该模型路径不含 MLA，不能把其他架构的 MLA 优化当成此路径结果。当前实现有 FP32 中间量，是否能安全移除未验证。**NOT TESTED**：内存事务合并、DRAM 硬件计数、CUDA Graph、异步流水线及不同上下文规模。缓存扩容结果见优化报告。

候选版同一 fixture 的单次插桩也退出 0：7 步 decode 大块 pread 为 7.229 GB、H2D 7.241 GB，相比基线的 8.085/8.096 GB 均少约 10.6%；prefill 字节量相同。候选插桩耗时比基线长，且它在独立参考引发内存/换页压力后运行，缓存条件并不匹配；不能用两次插桩耗时估算性能提升。原始文件为 `optimized_profile*`。
