# Qwen3.6 Native CUDA 性能归因

本报告对应 NeurX `main` 基线 `42ccca147e7f918e488de4e06890da2c933833be`、RTX 4060 Ti 16 GB、原始 BF16 checkpoint。本轮 profile 使用 Decode 基准的 32-token 输入，限制生成 8 token。这个短请求用于归因，长上下文的吞吐见 [性能基线](qwen36_baseline.md)。

## 测量口径

- CUPTI 记录 CUDA kernel、CUDA API 和各方向 memcpy。拦截器记录至少 1 MiB 的 `pread` 调用，耗时包含页缓存命中后的读出时间。物理磁盘流量需另行测量。启动窗口的同尺寸读写可能来自其他权重，专家流量归因只用于请求窗口。
- Prefill 从第一个 RMSNorm kernel 到第一次全词表 logits D2H 复制完成，Decode 从该复制到后续最后一次同类复制完成。初始化、重置、首批 embedding 和末尾 CPU 选 token 处在这些窗口之外。CLI 日志另记初始化和用户可见生成阶段。
- Kernel 表的百分比以各阶段 kernel 累计设备时间为分母。传输、`pread` 和 CUDA API 提供各自累计时间，可能相互重叠。CUDA 同步调用和同步 memcpy 的 API 时间包含设备等待。跨阶段边界的 API 调用未计入阶段累计。
- NVML 每 200 ms 抽样全设备使用量和利用率。H2D GB/s 按复制字节除以复制活跃时间算出。真 DRAM 带宽硬件计数器 **BLOCKED**，驱动为 `RmProfilingAdminOnly: 1` 且运行账户无管理员权限。CPU 硬件采样 **BLOCKED**，`nsys status --environment` 报告 `perf_event_paranoid=4` 且 `perf_event_open` 不可用。原始工具输出见本轮 `profile/tool_availability.txt`。

## 32-token 输入、8-token 输出实测

本次进程退出码 0，CUPTI 共记录 8 次完整 logits 出传，对应一次 prefill 和七次增量 decode。CLI 报告 metadata 0.00630 s、权重绑定与设备初始化 9.34888 s、TTFT 33.9425 s、decode 11.8747 s（0.5895 token/s）、峰值 RSS 367,100 KiB。插桩样本用于归因，未插桩吞吐见基线报告。

| 数据移动与调度 | Prefill | Decode |
| --- | ---: | ---: |
| 活动窗口 | 33.93001 s | 11.87345 s |
| GPU kernel 合计 | 7.03843 s / 44,613 次 | 1.82755 s / 12,831 次 |
| GPU kernel 或 memcpy 活跃区间并集 | 9.60341 s | 2.71593 s |
| 专家权重 `pread` | 25.604258 s / 20.762 GB | 8.605665 s / 7.235 GB |
| 专家权重 `pread` 占阶段窗 | 75.46% | 72.48% |
| 大块 `pread` 与 GPU 活跃区间无重叠的时间 | 22.47583 s | 8.33321 s |
| H2D 合计（耗时 / 流量 / 活跃带宽） | 2.559672 s / 20.815 GB / 8.13 GB/s | 0.885568 s / 7.247 GB / 8.18 GB/s |
| H2D 专家权重 | 2.554941 s / 20.762 GB | 0.884417 s / 7.235 GB |
| D2H 合计 | 0.005283 s / 0.061 GB | 0.002683 s / 0.020 GB |
| D2D KV 写入 | 0.000020 s / 1,310,720 B | 0.000130 s / 286,720 B |
| CUDA launch API | 0.457191 s / 44,612 次 | 0.149421 s / 12,831 次 |
| CUDA device synchronize API | 0.311439 s / 240 次 | 0.553197 s / 1,680 次 |
| CUDA memcpy API | 4.926412 s / 9,080 次 | 1.573659 s / 6,653 次 |
| CPU router softmax/Top-K 区间估计 | 0.017620 s / 40 次 | 0.004881 s / 280 次 |
| 推理期平均 GPU / 显存控制器活跃率 | 23.96% / 0.97% | 20.86% / 1.85% |
| 推理期设备峰值显存 | 12,011 MiB | 12,011 MiB |

CPU router 窗口从同一层 logits D2H API 返回到首次路由表 H2D API 开始，包含 CPU softmax、Top-K 及少量主机记账。两阶段分别匹配 40 和 280 次。大块 `pread` 时间来自进程侧，GPU 活跃并集来自 CUPTI kernel 和 copy，两者使用同一时基。

| Kernel 模块（秒及阶段设备 kernel 占比） | Prefill | Decode |
| --- | ---: | ---: |
| MoE router | 0.00877 s (0.12%) | 0.06013 s (3.29%) |
| MoE routed gate/up 投影 | 4.37051 s (62.09%) | 0.95085 s (52.03%) |
| MoE routed down 投影与累加 | 0.62985 s (8.95%) | 0.15033 s (8.23%) |
| MoE shared expert | 0.66066 s (9.39%) | 0.14965 s (8.19%) |
| MoE 缓冲处理、舍入及合并 | 0.00831 s (0.12%) | 0.00287 s (0.16%) |
| Attention QKV 与输出投影 | 0.22834 s (3.24%) | 0.11982 s (6.56%) |
| Attention RoPE 与 Q/K 归一化 | 0.00238 s (0.03%) | 0.00410 s (0.22%) |
| Attention QK、softmax、AV 与 KV 读 | 0.02581 s (0.37%) | 0.04217 s (2.31%) |
| DeltaNet 投影 | 0.98748 s (14.03%) | 0.21468 s (11.75%) |
| DeltaNet 状态与其他 | 0.09056 s (1.29%) | 0.01988 s (1.09%) |
| RMSNorm 与 residual | 0.01931 s (0.27%) | 0.06793 s (3.72%) |
| LM head 投影与输入类型转换 | 0.00645 s (0.09%) | 0.04513 s (2.47%) |

## 瓶颈判定

- **优先处理专家权重读取。** 两阶段所有 1 MiB 以上的 `pread` 均匹配路由专家切片大小。Prefill 为 6,600 次读取，即 3,300 次专家上传，覆盖 10,240 次专家使用。Decode 为 2,300 次读取，即 1,150 次未命中，对应 2,240 次专家使用和约 48.66% 缓存命中率。Decode 窗口中有 8.333 s 处于大块读取且 GPU 没有 kernel 或 copy 活动，占窗口约 70.2%。
- **专家 gate/up 是主要设备计算。** Decode 路由专家 gate/up 加 down/累加达到 60.3% 的 CUDA kernel 时间。单独优化它们仍受当前专家读取等待限制。短窗口里的 Top-K 主机计算、KV 更新和 CUDA launch API 耗时低于专家读取。
- **KV 与 CUDA 调度留作后续验证。** 该输入的 GQA 共 0.04217 s，占 Decode 整段约 0.36%。KV 的 D2D 写为 140 次、280 KiB，和每步十层两次写入的实现吻合。追踪窗口内 CUDA 分配和释放事件为零。显式同步及阻塞 memcpy 的 API 时间与设备活动重叠，消除 API 调用的收益需要独立对照。长上下文的 GQA 负载随可见位置增长，需单独进行长请求归因。

## 生产路径核对

- **MoE。** GPU 计算 router 投影，router logits 同步复制到 CPU，CPU 计算 softmax、Top-K 和权重，再上传路由表。多 token Prefill 按专家分组复用上传槽，同时保留每 token 的专家累加顺序。单 token 路径在不可变权重 LRU 未命中时同步读取 BF16 的 gate/up 和 down 切片，再分别上传。每个 gate/up 线程沿 hidden 维顺序规约，邻接线程读相隔一个权重行，属于可优化的访存模式。共享专家和专家累加分别由 CUDA kernels 执行。[MoE 路径](../../backend/platform/cuda/hybrid_moe_bf16.cu#L288) · [权重读出](../../backend/platform/cuda/qwen35_real_layer.cu#L29)
- **Attention。** QKV 与输出投影共用 `linear` kernel，Q/K 归一化与 partial RoPE 分别启动。门控 GQA kernel 内执行 QK、softmax、AV 和 K/V 读，BF16 路径重复计算分数以保留概率舍入。此次活动追踪以 kernel 为单位，QKV 与输出投影用时合计，GQA 内部用时合计。[Attention 调度](../../backend/platform/cuda/hybrid_attention_cuda.cu#L67) · [GQA kernel](../../backend/platform/cuda/gated_attention_kernels.cuh#L40)
- **KV Cache。** 十个 Full Attention 层各预分配两块连续 FP32 缓冲，布局为位置、KV head、head 内维度。容量合计 `10 × 2 × 2048 × 2 × 256 × 4` B，即 80 MiB。新 K/V 按位置追加，每个单 token 步骤跨十层写 40 KiB。重置只回退注意力位置，DeltaNet 另外清零其递归状态和卷积历史。多轮模式使用同一 session，继续追加 token。固定 KV 缓冲消除了该路径的逐步分配。CUDA 设备分配器碎片率未直接测量。[KV 分配和写入](../../backend/platform/cuda/hybrid_attention_cuda.cu#L49) · [DeltaNet 重置](../../backend/platform/cuda/hybrid_deltanet_bf16.cu#L93) · [CLI 多轮](../../backend/platform/cuda/qwen35_chat.cpp#L84)
- **缓存与运行时。** 当前解码专家缓存最多每层 28 项，每项 6 MiB，满配置总计 6720 MiB。可用容量由 12 GiB session 预算和设备剩余量共同约束，预留 512 MiB 余量。专家缓存随 session 存活，独立输入行的重置只处理 mixer 状态。生产层使用固定 workspace，层间通过主机缓冲和默认 CUDA stream 顺序推进。正式单序列路径存在多次阻塞 H2D/D2H，以及层内显式设备同步。[模型准入和缓存](../../backend/platform/cuda/qwen35_model_session.cu#L113) · [缓存上限](../../backend/platform/cuda/qwen35_cache_capacity.h#L9) · [层堆栈](../../backend/platform/cuda/hybrid_complete_stack.cu#L43)

## 复跑与原始证据

从仓库根目录运行。冻结二进制、已验证的 prompt、采样、活动采集器及日志保存在本轮构建目录。

```bash
run="$PWD/artifact/build/qwen36_perf_20261203_s5A7eY"
cupti="$PWD/artifact/reference-env/lib/python3.12/site-packages/nvidia/cuda_cupti"
gcc -O2 -fPIC -shared -I "$cupti/include" tool/profiling/qwen_cuda_activity.c \
    -L "$cupti/lib" -l:libcupti.so.12 -ldl -pthread -o "$run/profile/qwen_cuda_activity.so"
bash "$run/profile/run.sh" "$run/bin/qwen35_chat" "$run/prompts/decode32.txt" 8 repeat
```

采集脚本通过 `LD_PRELOAD` 将 collector 限定在单个推理进程内。也可直接复算本轮证据，整个过程只读取日志。

```bash
trace=artifact/build/qwen36_perf_20261203_s5A7eY/profile/baseline
python3 tool/profiling/qwen36_cuda_profile.py "$trace/activity.csv" \
    "$trace/runtime.log" --gpu-samples "$trace/gpu.csv"
```

原始证据位于 `profile/baseline/`，包含 `activity.csv`、`gpu.csv`、`runtime.log`、`summary.json` 和 SHA-256。采集和汇总工具见 [CUPTI collector](../../tool/profiling/qwen_cuda_activity.c) 和 [分阶段汇总器](../../tool/profiling/qwen36_cuda_profile.py)。
