## Phase 2 新增实际图片实验（最新）

受限但保持比例的 352×160 图片对应 grid 10×22、220 patches；独立 CPU 和生产 GPU 各自从相同预处理输入连续运行 27 层及 Merger，最终 [55,2048] relative L2 0.02831313875、cosine 0.9996148985、max abs 0.10546875，非有限值为零。两次生产输出 SHA-256 均为 `504b039a1e8378cdadebb46af6d164506720f065974cb72dc37177e5d6b2985c`。日志 `/tmp/neurx_native_multimodal_phase2/encoder_cpu_compare.log`。

Layer 26 最大差 928 的目标输出在 FC2 前输入已经不同；对两种输入分别使用相同权重隔离时，CPU FP64→BF16 与生产 FC2 各自匹配 4128 和 5056，输入差传播贡献约 932.18。该定位仅覆盖目标元素，不证明整个链数值验收通过；日志 `encoder_real_fc2.log`。未确认新生产 CUDA 缺陷。

真实图像问答及视觉因果性已实际运行，见 [Phase 2/3 报告](QWEN36_MULTIMODAL_PHASE3_IMAGE_QA.md)。正式数值验收仍 NOT VERIFIED；以下保留历史记录。

# Qwen3.6 Vision Phase 1.2 — 实验性连续层

## 最新状态：Phase 1.2 Closure

六组 2×2、4×4、8×8 各 seed 1/2 的 27 层独立连续实验均完成且输出有限。七项测试专用生产路径结构故障均被固定 2×4 seed 1 的独立 CPU 筛查检测；Layer 26 FC2 两种同输入各 4608 项的 CPU/GPU BF16 输出完全一致，目标差异可分解为上游输入传播及 BF16 舍入。正式功能推进和完整数值验收仍分别为 BLOCKED / NOT VERIFIED，原因是 Reference C 精度契约、逐阶段及输入范围尚未完整验收。

## 历史状态（上轮）

使用真实 checkpoint 的 Layer 0–26，已完成 **2×2、seed 1 的 27 层实验性独立连续传播**，以及单独的 2 层、4 层运行。CPU 和 GPU 从同一初始输入开始，各自持续传播自己的 hidden state；每层从 `blocks.<layer>` 加载对应权重，27 个 QKV tensor SHA-256 各不相同。全部输出有限。**正式功能推进仍为 BLOCKED，完整数值验收 NOT VERIFIED**：七项结构故障注入尚未完成，Reference C 和逐阶段数值契约尚未验收；Layer 26 的误差放大尚未完全归因。没有继续扩展其他网格或 seed。

基线 `main` / `2c8934d74bec41aed751599446b92def081d5322`。模型 `/app/shuwen/model/Qwen3.6-35B-A3B`；日志和构建位于 `/tmp/neurx_vision_multilayer_integration/`。保留历史修改和文件，没有修改 checkpoint、S 编译器或提交 Git commit。

## 独立参考和最终指标

A 是不做阶段 BF16 量化的 FP64 数学链；B 是 FP64 累加、阶段 BF16 舍入的近似链；C 是新增的顺序 FP32 累加、阶段 BF16 舍入诊断链。各链始终使用自身前一层输出，未消费 GPU 中间值。C 覆盖 Block 的主要计算流程，但 CPU 数学函数、表达式精度、FMA/库归约语义及逐阶段独立验证尚未完成，不能声称完整 Reference C 已通过验收。A/B 原实现的 bias 初值和精度语义也不能作为生产 cuBLAS 的精确契约。

| Layer 26 参考 | Max abs | RMSE | Relative L2 | Cosine | NaN/Inf |
|---|---:|---:|---:|---:|---:|
| A FP64 mathematical | 25.4891026202 | 0.513066351083 | 0.00828168808352 | 0.999988310878 | 0 |
| B FP64 + BF16 stages | 48 | 0.917249595279 | 0.0148415799643 | 0.999932276163 | 0 |
| C FP32 + BF16 stages | 32 | 0.648831966635 | 0.0103145960318 | 0.999983033982 | 0 |

B 的误差最大点 index 2818，CPU 2080、GPU 2128，参考最大幅值 2304。上表不表示这些误差满足验收阈值。每层 MAE、RMSE、relative L2、cosine、最大误差、非有限数、完整匹配数、BF16 ULP 分桶和 QKV 哈希见同名 JSON 及 `diagnostic_27.log`。ULP 分桶为 0、1、2、3、4、≥5；A 的数据由 FP64 值转 FP32 后再取高位，不能作为 BF16 数学参考的严格 ULP 验收。GPU 内存数据为全设备空闲量采样，不是进程峰值。各层 GPU host wall time 包含调用内部的加载、分配和复制，不是 kernel 时间。

## Layer 26 误差定位

以独立连续 B 链的中间结果对照实际生产 Block 的 observer 缓冲：Norm1 输出 max abs 0.234375，QKV 0.18359375，RoPE 0.18359375，AV 0.132751464844，attention projection 0.078125，Norm2 0.90625，FC1 1.5，FC2 48。FC2 index 2818 的参考为 2096、生产输出 2144。进入 Layer 26 时两链已有不同输入，故这是一条误差传播对照，不是 FC2 同输入隔离；尚不能判断 FC2 归约与上游误差各自的贡献，也没有确认生产缺陷。日志 `trace_27.log`。该观察导致暂停扩大输入矩阵。

## 权重、观测、安全和文本

独立 Python safetensors 解析器记录 12 个 Layer 0 tensor 的名称、shape、dtype、shard、绝对 offset、字节数、SHA-256 到 `raw/manifest.json`。2×2、4×4、8×8、16×16 四种固定输入分别执行 checkpoint raw 与 binding 逐字节比对、实际生产设备 FP32 位模式与 BF16 独立展开逐元素比较；均 0 mismatch，并检查预期 tensor 名称、重复、缺失、形状和数量。这里的 SHA-256 来自 raw payload，字节比对与设备位模式检验提供跨路径一致性证据。

Observer 已修复 RoPE/AV operator 标签，新增尺寸溢出/非法 shape 检查及 scope 不可复制；四个网格的 disabled/enabled Block 最终输出使用 `memcmp` 位模式比较一致。8×8 seed 2 真实 Block 直接读取目标 index 的 AV `0.09716796875`、projection GEMM pre-bias `-6.57827997208`、projection BF16 output `-9.5`；该测试 disabled/enabled 输出位模式一致。post-bias pre-round、生产 residual 和更多 kernel 内部阶段、完整 dtype/stride 元数据仍未观测，默认 stream 以外未验证。接口默认关闭时不增加 GPU 分配、同步或回读。

本轮 memcheck/initcheck 对 8×8 seed 2、16×16 观测测试和独立连续 27 层各实际执行一次，均退出 0、零错误；27 层 sanitizer 使用 observer 加固前编译的可执行文件，后续新增生产阶段观测测试也分别执行 memcheck/initcheck，均零错误。原始日志 `*check*.log`。这些检查不覆盖所有输入。

固定提示 `Explain how a seed germinates.`、greedy 4 token 文本 smoke 退出 0，输出 `Seed germination is`，TTFT 23.1924 s、decode 0.840844 tokens/s；采样进程 GPU 峰值 11704 MiB（0.25 秒采样，可能低于瞬时峰值）。缺 input/output token IDs、完整 logits NaN/Inf 和可信 ID 历史基线，完整文本回归 NOT VERIFIED。

## 门禁与剩余工作

新增 `make qwen36-vision-multilayer-acceptance`，实际构建并运行 27 层，检查完整 layer index、27 个不同 QKV 哈希和非有限值；实验完成但数值验收缺证时 make 返回 2。现有 `make qwen36-vision-layer0-acceptance` 已接入 checkpoint raw、binding 与生产设备审计，实际返回 2。两个门禁没有接入全部要求；没有降低 B5、C3、D2 门禁。

七项要求的集成结构负对照本轮完成 **0/7**，不是 PASS；完整 Reference C、五网格两 seed 逐阶段对照、有限范围数值契约、完整 production observer、性能分项及更多输入安全验证尚缺。下一步先隔离 Layer 26 FC2 上游传播和同输入计算，再完成七项实际故障注入及门禁；之后扩展连续层输入。完整 Vision Encoder 仍需完成真实图像预处理、patch/position embedding、全部 blocks、Patch Merger、视觉特征到文本 token 的接入与真实图片问答回归。


## Phase 1.2 Closure：本轮结果

以下六组均实际执行全部 27 层；CPU A/B/C 与 GPU 各自独立连续传播，没有逐层使用 GPU 输出重置 CPU。表格为 Layer 26 与 B（FP64 累加、阶段 BF16 舍入近似链）比较，非正式验收阈值。

| grid | seed | Max abs | RMSE | Relative L2 | Cosine | NaN/Inf |
|---|---:|---:|---:|---:|---:|---:|
| 2x2 | 1 | 48 | 0.917249595279 | 0.0148415799643 | 0.999932276163 | 0 |
| 2x2 | 2 | 96 | 2.02505229391 | 0.0263301290369 | 0.99983903068 | 0 |
| 4x4 | 1 | 88 | 1.06533476536 | 0.0143169350051 | 0.999897776603 | 0 |
| 4x4 | 2 | 176 | 1.87904988124 | 0.0238804870421 | 0.99975545023 | 0 |
| 8x8 | 1 | 144 | 1.71369596658 | 0.0232782087175 | 0.999730345484 | 0 |
| 8x8 | 2 | 176 | 2.05065863633 | 0.0257867711813 | 0.999674092379 | 0 |

全部 27 层共 324 个 checkpoint raw 与 binding tensor 的名称、shape、dtype、大小和 SHA-256 独立核对均匹配；完整清单在 `/tmp/neurx_vision_phase1_2_closure/identity_324.json`。Layer 0、13、26 的各 12 个实际生产设备 weight/bias 均与 BF16 展开逐位匹配；未审计其余层的生产设备缓冲。

七项测试专用故障：QKV 分区错位、RoPE 高宽错位、scale×2、causal mask、缺 residual1、ReLU 替代 GELU、缺 residual2。每项从当前生产源生成独立临时变体并运行真实 Block，正常和变体均与独立 CPU BF16 近似链对照；固定 2×4 seed 1 的 relative-L2 结构筛查限制为 `2^-7`（BF16 在 1 附近的间距，并非全链理论上界）。正常断言相对 L2 `8.9673e-5`，故障分别为 `1.4537, 0.04899, 0.04321, 0.22182, 0.77689, 0.35053, 1.29392`，均触发断言；七个故障进程本身退出 0，筛查断言各为 1，正常断言为 0。该有限样本结构筛查 7/7，不代表完整数值契约。JSON `/tmp/neurx_vision_phase1_2_closure/structural_v2/result.json`；已接入既有 Layer 0 门禁。

Layer 26 FC2 的两种输入分别做独立 CPU FP64 和生产 CUDA FC2，均 4608/4608 BF16 一致；目标 48 差由上游输入传播约 35.5871 和两端 BF16 量化偏差之差约 12.4129 组成。实际生产 GEMM pre-bias 已捕获，post-bias pre-round 仅为推导值。详情见 [FC2 隔离报告](QWEN36_VISION_PHASE1_2_FC2_ISOLATION.md)。

A/B/C 三链已在 Layer 0 五种网格和两组 seed 实际运行；C 与生产的 Norm1、QKV、RoPE 输出、AV、投影、Norm2、FC1、FC2 输入和 FC2 输出逐阶段指标（含分位数和 ULP 分桶）见 `c_stages_*` 日志。QK、scale、softmax、残差等尚未直接比较，FP32 数学函数、FMA 与 bias 契约以及独立容差尚未完整验收，Reference C 仍 NOT VERIFIED。

Layer 26 FC2 隔离、scale 故障生产变体、真实图片完整 Encoder 各执行 memcheck/initcheck 均为 0 errors；FC2 程序包含当前源码重建的 27 层路径。文本固定提示实际输出 token IDs `[40098,16731,31039,369]`，21 个 input IDs 和每步 logits 的 NaN/Inf 均记录在机器报告中，4 次 logits 检查均为 0；采样进程 GPU 峰值 11704 MiB，TTFT 17.1307 s，decode 1.04683 tokens/s。无可信历史 token ID 基线，完整文本回归 NOT VERIFIED。

`make qwen36-vision-structural-negative-test` 返回 0；既有 `make qwen36-vision-layer0-acceptance` 接入七项筛查后仍返回 2（未完成的完整验收）；`make qwen36-vision-encoder-acceptance` 实验运行完成但因数值验收未完成返回 2。GNU make 会将配方非零统一报告为 2，应与各 Python 程序实际状态区分。完整编码器合成和真实图像实验见 [Encoder 报告](QWEN36_VISION_PHASE1_3_ENCODER.md)。正式 Phase 1.2 READY 暂不宣布；剩余债务包括 Reference C 正式验证、结构筛查多样输入与阶段独立断言、完整多层数值契约、真实预处理和最终视觉特征 CPU 对照、生产实际缓冲剩余层覆盖及可靠文本基线。
