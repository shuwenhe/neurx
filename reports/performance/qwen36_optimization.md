# Qwen3.6-35B-A3B 性能优化与验收

## 单项优化

本轮 32 输入、8 输出的 CUDA trace 中，7 个 decode 步骤出现 1,150 次专家权重缓存未命中。大块 expert `pread` 为 7.235 GB，占 11.873 s 窗口中的 8.606 s。基线的分组 prefill 经临时缓冲上传专家，单次冷进程请求转入 decode 时，已有专家缓存为空。 [性能归因](qwen36_profiling.md)

候选让分组 prefill 把每个分块最后一行选中的不可变 BF16 专家直接上传到现有 LRU 槽。同一个专家分组继续复用相同设备指针。实验以减少进入 decode 后的权重读取为目标。基线与候选用同一 prompt、同一输出长度、分进程交替运行，跟踪 CUDA 分配、全设备显存、输出字节和全词表 logits。

| 验收项 | 本轮状态 |
| --- | --- |
| 基线 CUPTI 与 I/O 归因 | PASS |
| 缓存复用回归与候选构建 | PASS，旧实现触发预期失败，候选通过真实 checkpoint 探针 |
| 交替前后对比、I/O 与显存差异 | PENDING |
| 原始中文 8 token、英文 32/128 token、多轮 | PENDING |
| 生产 logits、独立 BF16 数值参考 | PENDING |
| CUDA memcheck、initcheck | PENDING |

## 同输入的专家 I/O

32 输入、8 输出的两份 CUPTI trace 生成了逐字节相同的文本，均退出 0。以下比较相同请求的操作计数和字节量。无插桩交替样本用于吞吐比较。

| 阶段 | 基线专家上传 | 候选专家上传 | 基线专家读取 GB | 候选专家读取 GB | 字节变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prefill | 3,300 | 3,300 | 20.762 | 20.762 | 0.00% |
| Decode 7 步 | 1,150 | 1,033 | 7.235 | 6.499 | −10.17% |

本次 decode 的 2,240 次专家访问中，命中率由约 48.66% 提升至 53.88%。跟踪的 CUDA 分配均为 12,010,044,192 字节。新增缓存命中来自现有槽，未增加分配。原始 trace 位于本轮构建目录下的 `profile/baseline/` 和 `profile/candidate/`。

## vLLM 同条件对比

| 指标 | NeurX | vLLM |
| --- | --- | --- |
| 模型加载 | 见未插桩基线 | BLOCKED |
| TTFT | 见未插桩基线 | BLOCKED |
| Prefill / Decode TPS | 见未插桩基线 | BLOCKED |
| 峰值显存、GPU 利用率 | 见未插桩基线 | BLOCKED |

本机 vLLM 源码 `632ba4f90c` 注册了模型配置中的 `Qwen3_5MoeForConditionalGeneration`。本轮 CPU-only 导入 `LLM` 失败，原因为缺少 `cloudpickle`，且没有现成的 vLLM CLI 或编译扩展。

读取全部 26 个分片头后，BF16 文本权重合计约 64.56 GiB，其中路由专家 60.00 GiB。不含视觉和 MTP，且把整张 16,380 MiB GPU 用于权重的理想下限，仍需约 48.56 GiB 主机权重存储。本机物理内存为 31.10 GiB。现有 UVA 和 prefetch offload 实现将卸载的参数驻留在主机内存。本轮未启动 vLLM 模型加载，容量结论来自文件头、硬件与 offload 源码核算。公平对比状态为 **BLOCKED**。 [本轮基线](qwen36_baseline.md)

原始命令和输出在 `artifact/build/qwen36_perf_20261203_s5A7eY/vllm/`。后续同条件比较应使用同一 BF16 checkpoint、文本路径、2048-token 上下文、batch size 1、相同 prompt token ID、greedy 规则和实际输出长度。

## 后续工作

短请求的主要等待出现在专家权重读取。当前实验先验证现有 GPU 缓存的跨阶段复用。剩余方向包括验证长请求的 GQA 占比、实测专家读取与设备计算的流水重叠，以及在获得性能计数器权限后测量 DRAM 流量。
