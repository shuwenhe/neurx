# Qwen3.6 KV Cache 内存分析

状态：**PARTIAL**。更新：2026-12-03T08:57:52+00:00。实验目录：`artifact/build/qwen36_phase4_20261203_arSx8J/`。

**NOT TESTED（allocator 实测）**：独立追踪副本已构建并排队，尚未执行。根据源码及配置的申请大小推导：10 个 Attention 层 K/V 合计 80 MiB；30 个 DeltaNet FP32 state 合计 60 MiB，BF16 convolution history 合计 1.875 MiB。这些是计算值，不能当作本轮 allocator 实测。

K/V 按 2048 位置预分配，因此输入 1900 和 2047 不会各自重新申请该固定缓冲；逻辑有效位置不同，不能把进程总显存变化归因于 KV。模型权重、临时 activation、workspace、其余分配的完整分类以及 CUDA reserved/allocated 区分仍为 NOT TESTED。
