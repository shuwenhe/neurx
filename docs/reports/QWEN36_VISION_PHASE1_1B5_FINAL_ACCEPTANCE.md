# Qwen3.6 Vision Phase 1.1-B5：验收门禁结果

日期：2026-12-09。**最终门禁未关闭；Norm 1 与 QKV 均 NOT VERIFIED。** 本报告是截至当前执行结果，不是完整验收证明。

## 基线与环境

开始于 `main`，HEAD `2c8934d74bec41aed751599446b92def081d5322`；保留 B1–B4 全部已有未跟踪文件。RTX 4060 Ti 16 GiB，driver 580.159.03，NVCC 12.0.140，B3 运行时 cuBLAS 120002。测试开始 GPU 可用，空闲约 14498 MiB，全设备使用量包含桌面进程。未修改 checkpoint、S 编译器或生产 CUDA kernel；未覆盖已有构建产物。

## 状态和范围

| 项目 | 状态 | 范围 / 缺口 |
|---|---|---|
| BF16 RNE | PASS（限 20 个 FP32 输入案例） | 手写预期表；NaN 按类别、不要求 payload；不代表所有位模式或直接 FP64→BF16 |
| Norm 1 | NOT VERIFIED | B4 多输入对照有证据，未形成完整逐阶段数值契约、生产缓冲观测 |
| QKV | NOT VERIFIED | B4 同输入和逐输出记录有证据，缺少完整自动判定及生产路径实际回读 |
| Production Device Readback | NOT VERIFIED | 仅 B2 测试自建缓冲回读；不能冒充生产算子内部 buffer |
| Acceptance Negative Controls | NOT VERIFIED | 已验证一项舍入位错误；其余六项未实现 |
| CUDA Memory Safety | NOT VERIFIED | 旧 probe 156 份矩阵日志和 B5 oracle 插桩有结果，不覆盖最终完整验收程序及生产观测路径 |
| Text Inference Regression | NOT VERIFIED | 当前源码构建的真实模型 4 token 运行成功、文本与历史基线一致；缺生成 token IDs、完整 logits 非有限检查与峰值 GPU 显存 |
| Full Layer 0 | NOT VERIFIED | 尚未完成完整 Layer 0 |

## 生产设备回读

当前生产 Norm/QKV 函数内部 `cudaMalloc` 的缓冲区没有暴露可观察接口。B2 测试对原始 BF16、binding、FP32 展开、独立测试缓冲区做了回读；这些结果不能证明实际生产缓冲，也无法证明 GPU GEMM 前最终消费数据。B5 未加入生产代码观测接口；此项是测试基础设施缺口，未发现证据表明生产实现有缺陷。该缺口影响 Norm/QKV 的完整验收，不妨碍在明确其未验收状态下进行独立 Attention 诊断。

## BF16 独立预期表和负对照

`test/native-construction/qwen36_vision_b5_bf16_oracle.cu` 提供 20 项手写 expected BF16 位模式，包含正负零、正规数、无穷、NaN、次正规数、最小正规数、最大有限值、溢出边界、正负中点、tie-to-even 和中点两侧；实际 CPU 和 CUDA 转换各自与固定预期比较。20/20 通过，NaN CUDA 输出 `0x7fff`、CPU `0x7fc0`，两者均为 NaN，未要求 payload 一致。`--negative` 在独立测试中翻转一个输出位，报告 `pos_normal` FAIL、进程退出 1。权重/输入/layout/bias/NaN/超界六项负对照未完成。

双重舍入示例：精确 FP64 `1 + 2^-8 + 2^-25 = 1.0039062798023224` 高于 BF16 `0x3f80` 与 `0x3f81` 的中点，直接 RNE 为 `0x3f81`；先舍入为 FP32 得 `1.00390625`（恰为中点），再 BF16 RNE 得偶数 `0x3f80`。这是数学分析与 Python FP32 转换演示，尚未成为独立自动化双重舍入断言；FP64 dot 也不是无条件精确实数。

## Norm 与 QKV 数值模型

B3 目标点的 mean/variance 相同而 invstd 首次相差 1 FP32 ULP，后续 affine 分别处于或跨过 BF16 中点；B4 覆盖 13 个固定输入和 26 个共同输入 QKV 实验。独立 cuBLAS 输出经 bias 和 BF16 舍入与生产最终结果一致，相关分析与数据见 B3/B4 报告与 `/tmp/neurx_vision_phase1_1b4/`。测试 trace 不是生产 kernel 寄存器直接观测。

[CUDA 12.0 Programming Guide 数学函数表](https://docs.nvidia.com/cuda/archive/12.0.0/cuda-c-programming-guide/index.html#mathematical-functions-appendix)列出 `rsqrtf` 2 ULP；同一文档明确这些数字来自广泛但非穷尽测试、不是保证界，且它比较的是正确舍入参考，不是 CPU `1/sqrtf` 与 GPU `rsqrtf` 的直接差值。因此不能仅根据两个样本将 1 ULP 定为全域契约。

对 `u=2^-24`，`gamma_k=ku/(1-ku)` 和 `A=sum|x_i w_i|`，在正确舍入、无异常溢出/下溢和适当逐操作误差模型下，可用 `gamma_k A` 构造条件性点积界；若已有 `E_dot`，bias 加法的条件性界可写为 `E_dot + u*(|s+b|+E_dot)`。BF16 输入的有效位数乘积在指数范围允许时可精确表示为 FP32；实际是否满足需逐项检查。独立乘加、FMA 和并行树的操作次数及条件不同；cuBLAS 未公开本次内部归约树，不能把该理论式称为已证明的 cuBLAS 硬界。BF16 RNE 与中点敏感性应单独验收，不能只设统一 ULP 阈值。完整逐阶段容差和高精度边界交叉验证尚未实现，不能宣布 Norm/QKV PASS。

## 自动入口和 Sanitizer

`make qwen36-vision-norm-qkv-acceptance` 运行 `scripts/qwen36_vision_b5_gate.py`：从源码在 `/tmp/neurx_vision_phase1_1b5/` 构建独立 BF16 oracle，执行正例及负对照，生成机器可读 `acceptance.json`。快照见 `docs/reports/QWEN36_VISION_PHASE1_1B5_ACCEPTANCE.json`。该入口目前**仅自动验收 20 个 BF16 案例与一个负对照**，其余项目显式标记 NOT VERIFIED；不满足全部项目时 Python 返回 2，make 返回非零，不能统计为整体 PASS。BF16 失败返回 1。旧 probe 重命名 main 的警告未清理，Norm/QKV 测试尚未接入统一门禁。

新 BF16 程序 memcheck、initcheck 各两次均实际输出 `ERROR SUMMARY: 0 errors`，完整日志位于 `/tmp/neurx_vision_phase1_1b5/oracle_*check*.log`。B4 报告记录的 156 份旧 probe matrix 日志保留在 `/tmp/neurx_vision_phase1_1b4/`；它们不自动覆盖新门禁或生产观测接口。

## 文本推理回归

使用 `make /tmp/neurx_vision_phase1_1b5/qwen35_chat QWEN35_NATIVE_DIR=/tmp/neurx_vision_phase1_1b5 QWEN35_CUDA_ARCH=sm_89` 从当前源码构建，并以真实 checkpoint、B3 历史基线同一英文提示、greedy 4 tokens 运行，退出 0。输出文本 `The process begins when` 与 `artifact/build/qwen36_baseline_20261203_091807/run_4_0.log` 相同。当前 prefill 30.0774 s、TTFT 30.0797 s、decode 0.786933 tokens/s；历史基线 TTFT 20.0532 s、decode 0.813361 tokens/s。两次环境和缓存/桌面 GPU 负载未受控，不能归因性能变化。当前程序输出 `tracked_device_bytes=12143819552` 为跟踪量，**不是实测进程峰值**；未采样峰值 GPU 显存，也没有生成 token IDs 或完整 logits 的 NaN/Inf 证据，因此不能判定完整文本回归 PASS。完整构建/运行日志位于 `/tmp/neurx_vision_phase1_1b5/`。

## 决策与剩余工作

B5 尚未达到 Norm/QKV 最终验收条件。可在明确这两项尚未验收、不得作为已证基线的前提下开展 Phase 1.1-C 独立 Attention/RoPE 诊断；不应宣布整层通过。要关闭本门禁，需在默认关闭且不改变常规路径的条件下实现实际生产设备缓冲观测，补全独立高精度和舍入预期、全部负对照及自动化阶段契约，清理旧 probe 编译警告，并完成可比的 token-ID/非有限值/峰值显存文本回归。上述为证据和测试基础设施缺口，不等同已发现生产数值缺陷。
