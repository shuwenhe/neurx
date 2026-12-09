# Qwen3.6 Vision Phase 1.1-C：2D RoPE 与 Attention 进度

2026-12-09。**固定输入、投影前的 RoPE→attention kernel 链通过局部断言；完整独立 Attention 验收 NOT VERIFIED。**

## 基线和架构

开始时 `main` / `2c8934d74bec41aed751599446b92def081d5322`，保留已有 makefile 修改及所有未跟踪文件。RTX 4060 Ti 16 GiB，driver 580.159.03、NVCC 12.0.140；开始时全设备约 14494 MiB 空闲。`Qwen35VisionBinding::open` 根据真实 checkpoint 验证全部视觉张量 shape/dtype，实际配置 depth 27、hidden 1152、16 heads、head dim 72、QKV 3456、patch 16、temporal patch 2、spatial merge 2。B3 实测 cuBLAS 120002；本测试不执行 cuBLAS 或权重投影。

[Qwen3.5 MoE 官方实现](https://github.com/huggingface/transformers/blob/main/src/transformers/models/qwen3_5_moe/modeling_qwen3_5_moe.py)定义视觉轴向 2D RoPE、QKV reshape `[sequence,3,heads,head_dim]`、head scale `1/sqrt(head_dim)`、非因果 attention，以及按序列边界分段。当前生产 CUDA 使用 `[token,3,hidden]` 连续 Q/K/V，内部按 head 切片，视觉空间坐标按 2×2 merge 块重排；每个 head 的前/后半维配对，前半的 18 组频率分别来自高度和宽度；视觉 RoPE 与文本三轴 MRoPE 是不同路径。生产 attention 接口仅支持单图、网格最多 1024 patch；尚不能据此推断多图或视频分段正确。

生产实现对 Q/K 旋转结果作 BF16 RNE；score 的 FP32 dot 先 BF16、乘 scale 后再 BF16，softmax 用 float 计算并对概率 BF16 舍入，AV 输出 BF16，再通过输出线性投影。官方可配置 attention 后端的数值顺序可能不同，当前测试验证的是当前实现的明确语义，不是所有官方后端逐位一致证明。

## 实现和有限范围结果

新增 `test/native-construction/qwen36_vision_1c_rope_attention.cu`：测试翻译单元包含生产 `.cu`，直接调用实际 `rotate` 和 `attention` kernels；固定合成 BF16 Q/K/V 独立构造，CPU 通过 merge 块坐标枚举、double 三角函数和 BF16 各阶段舍入建立参考链，CPU 后续不消费 GPU 中间值。输入不经过尚未验收的 Norm/QKV。输出仅到 AV/拼接，未包含真实 Layer 0 output projection。固定输入单一模式且仅单图，不构成全部要求的零、单通道、随机、极端 softmax 或多序列测试。

| Grid | tokens | RoPE max abs | Attention 链 max abs | Attention 链 RMSE | NaN/Inf |
|---|---:|---:|---:|---:|---:|
| 2×2 | 4 | 0 | 0 | 0 | 0 |
| 2×4 | 8 | 0 | 0 | 0 | 0 |
| 4×2 | 8 | 0 | 0 | 0 | 0 |
| 4×4 | 16 | 0 | 0 | 0 | 0 |
| 8×8 | 64 | 0 | 0.0000610352 | 0.000000756037 | 0 |

五组 V 在旋转后均逐元素不变。测试的局部阈值 max abs `0.001953125` 对该输入绝对幅值不超过 0.25 的样本约为其 BF16 量化间隔量级的保守诊断界；尚未推导包含 softmax、规约和中点边界的全范围严格界。绝对阈值仅是本固定输入回归断言，不能用于完整验收。详细 shape、mean abs、relative 及事件时间见 `/tmp/neurx_vision_phase1_1c/run2.log`；FP32 ULP、逐阶段 QK/softmax 概率、范数性质及解析值检查尚未完成。

## 负对照、安全和性能

修改参考侧的位置轴、Q/K transpose、scale、causal mask、head 映射五种负对照，五项均返回 1，证明该固定样本的比较能发现这些注入错误；不是生产代码故障。`scripts/run_cuda_sanitizer.py` 对正常测试运行 memcheck、initcheck 各一次，均 `ERROR SUMMARY: 0 errors`；其他边界输入及完整投影链未覆盖。

CUDA events 对当前样本记录生产 RoPE 与合并 QK/softmax/AV kernel 时间：第二次正常运行 8×8 分别约 0.0113 ms / 1.2033 ms；2×2 的首次 kernel 时间含冷启动，不宜比较。无法从合并 kernel 分离 QK、softmax、AV 时间。进程峰值 allocation、完整 stage 时间及输出投影时间 **NOT VERIFIED**；系统全设备初始空闲不可当进程峰值。

## 自动入口和状态

`make qwen36-vision-attention-acceptance` 构建到 `/tmp/neurx_vision_phase1_1c/`，运行正例和五个负对照并写机器可读 JSON；局部断言失败返回非零，局部通过但完整投影链未验收时脚本返回 2（make 返回非零），不能统计为完整 PASS。快照：`docs/reports/QWEN36_VISION_PHASE1_1C_ATTENTION_VALIDATION.json`。现有 `make qwen36-vision-norm-qkv-acceptance` 未删除或弱化。

| 项目 | 状态 | 适用范围 |
|---|---|---|
| BF16 RNE | PASS（有限范围） | B5 20 个 FP32 输入案例 |
| Norm 1 / QKV | NOT VERIFIED | 保留 B5 债务 |
| 2D Spatial RoPE | NOT VERIFIED | 固定输入五网格局部比较通过，未覆盖全部性质和边界 |
| QK Score / Scaling / Softmax / Attention × V | NOT VERIFIED | 合并 kernel 链局部比较通过，未单独观测并完成解析测试 |
| Output Projection | NOT VERIFIED | 本次未执行真实权重投影对照 |
| Independent Attention Chain | NOT VERIFIED | 未包含 output projection 和完整输入矩阵 |
| MLP | NOT STARTED | 本阶段未开始 |
| Full Layer 0 | NOT VERIFIED | 多个前置项未验收 |

下一步应先增加手写解析 attention 案例、极端/非方形/单 head 测试与细粒度 score/probability 观测，使用真实 Layer 0 projection 权重完成独立 CPU 全链并制定分阶段容差；再补全峰值显存、时间及 sanitizer。完整链未通过，不宜宣布已满足 Phase 1.1-D 的进入条件。
