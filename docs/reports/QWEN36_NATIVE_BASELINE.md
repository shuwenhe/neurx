# Qwen3.6 原生推理基线（2026-12-03）

状态：**PARTIAL**。本轮在 main、起始 HEAD `d898e7e8918ed48bd1e5d4152ed7e90808c5481c`，RTX 4060 Ti 16,380 MiB 上完成实测。GPU 同时运行桌面程序。原始日志和 0.5 秒 GPU 全设备采样位于 `artifact/build/qwen36_baseline_20261203_091807/`。所有下表运行退出码 0，输入为同一英文提示（30 tokens），greedy 生成。元数据加载约 0.006 秒。峰值是全设备采样值，不是进程专属显存；利用率是采样周期均值，包含初始化。Prefill tok/s=30/prefill 秒，decode tok/s 不包括首 token。

| 输出上限/实际 | 权重绑定 s | TTFT s | Prefill tok/s | Decode tok/s | GPU 峰值 MiB | GPU 均值 % | RSS KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1/1 | 9.470 | 20.338 | 1.475 | 不适用 | 10653 | 32.68 | 359292 |
| 4/4 首次 | 5.254 | 20.053 | 1.496 | 0.813 | 10844 | 34.49 | 359336 |
| 4/4 重复 | 8.818 | 20.132 | 1.490 | 0.942 | 10488 | 34.44 | 359404 |
| 16/16 | 8.696 | 19.949 | 1.504 | 1.296 | 10438 | 36.40 | 359336 |
| 32/32 | 8.794 | 19.590 | 1.532 | 1.381 | 10315 | 39.15 | 359372 |
| 128/128 | 8.685 | 18.582 | 1.615 | 1.513 | 10314 | 48.25 | 359336 |

**PASS**：上述真实模型长度矩阵。**PARTIAL**：4 token 重复两次，其余仅一次；每次启动新进程，首次运行页缓存状态未知，后续也未保证全部文件热缓存。**NOT TESTED**：受控冷页缓存（未清除系统缓存）、受控热缓存、多轮、长时间稳定性。PCIe/读取见本轮性能分析，不将插桩结果当无插桩性能。

复现：`printf '%s\n' 'Write a detailed explanation of how a seed grows into a tree, in five complete sentences.' | make inference CHAT_MODEL_PATH=/app/shuwen/model/Qwen3.6-35B-A3B CHAT_MAX_NEW_TOKENS=32`。
