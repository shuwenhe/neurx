# Qwen3.6 KV Cache 内存分析

状态：**PARTIAL**。更新：2026-12-03T09:45:23+00:00。实验目录：`artifact/build/qwen36_phase4_20261203_arSx8J/`。

以下来自本轮原生 allocator 插桩：每条 alloc 在 `cudaMalloc` 成功后记录地址和尺寸，每条 free 记录 `cudaFree` 状态；同一指针匹配，不重复计算。峰值为该类别同时存活的申请字节。

| 类别 | 峰值 MiB | 分配次数 | 成功释放次数 | 结束存活 MiB |
|---|---:|---:|---:|---:|
| attention_k | 40.0000 | 10 | 10 | 0.0000 |
| attention_v | 40.0000 | 10 | 10 | 0.0000 |
| delta_history | 1.8750 | 30 | 30 | 0.0000 |
| delta_state | 60.0000 | 30 | 30 | 0.0000 |
| expert_cache | 6720.0000 | 40 | 40 | 0.0000 |

探针以单模型 session 初始化后关闭，未运行 token；因此缓存 reuse/eviction 次数、跨请求共享和动态临时分配尚未测量。

K/V 按 2048 位置预分配，因此输入 1900 和 2047 不会各自重新申请该固定缓冲；逻辑有效位置不同，不能把进程总显存变化归因于 KV。模型权重、临时 activation、workspace、其余分配的完整分类以及 CUDA reserved/allocated 区分仍为 NOT TESTED。
