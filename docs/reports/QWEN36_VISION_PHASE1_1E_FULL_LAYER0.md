# Qwen3.6 Vision Phase 1.1-E — Full Layer 0

## 最新状态：Phase 1.2 Closure

七项结构故障在固定 2×4 seed 1 的测试专用生产路径中均被独立 CPU 筛查检测；完整 Layer 0 数值验收仍 NOT VERIFIED。六组连续 27 层、Layer 26 同输入 FC2 隔离与图片 Encoder 实验见 [Phase 1.2 报告](QWEN36_VISION_PHASE1_2_MULTILAYER.md) 和 [Phase 1.3 报告](QWEN36_VISION_PHASE1_3_ENCODER.md)。

## 历史状态：连续层实验

真实 Layer 0–26 已在 2×2 seed 1 上实验性连续执行，CPU/GPU 各自传播，所有输出有限；这不是正式验收。Layer 26 在 FC2 首次观察到最大绝对差 48，原因尚未完全隔离，暂不扩展其他输入。Layer 0 完整验收 NOT VERIFIED，Phase 1.2 正式功能推进 BLOCKED。12 个 Layer 0 tensor 的 raw checkpoint、binding 和实际设备位模式在四种固定网格上比对一致。详见 [多层实验报告](QWEN36_VISION_PHASE1_2_MULTILAYER.md) 与同名 JSON。以下为此前历史状态。

## 历史结论（上轮）

已实现部分默认关闭的生产设备缓冲观测，并在真实 Block 上验证 12 个设备权重/bias 与 binding BF16 展开逐元素一致；完整观测接口、独立 checkpoint 审计、Reference C 和七项结构负对照尚未完成。**Layer 0 完整验收 NOT VERIFIED，Phase 1.2 功能推进 BLOCKED，尚未执行多层。** 本轮细节见文末；以下是此前 Phase 1.1-E 的历史记录。

## 历史结论与范围

真实生产 `qwen35_vision_block` 公共入口已使用真实 Layer 0 的 12 个 tensor 在五种网格、两组固定输入上执行；十组输出均为有限值。**Functional Integration、Numerical Acceptance、Production Residual、Weight Binding、Negative Controls、CUDA Memory Safety 的完整验收均为 NOT VERIFIED**。公共入口在这些输入上实际运行，但这不是接口完整性验收。8×8 seed 2 的最大差异仍待解释；目前不应据此进入 Phase 1.2，也不应把该差异认定为生产缺陷。此前 B5、C3、D2 的未关闭债务继续保留。本阶段没有修改生产 CUDA 代码，也没有使用 PyTorch。

## 基线与环境

- 分支 `main`，HEAD `2c8934d74bec41aed751599446b92def081d5322`；开始时已有未提交及未跟踪文件，均予保留。
- 模型 `/app/shuwen/model/Qwen3.6-35B-A3B`；RTX 4060 Ti 16 GB，driver 580.159.03，nvcc 12.0.140。
- 构建和原始日志 `/tmp/neurx_vision_phase1_1e/`。未发现另外一份 Phase 1.1-E 实施要求文件；按本次用户要求执行。
- B5、C3、D2 报告中的数值、设备回读和文本回归等未关闭事项并未因本次结果自动通过。

## 实验设计与限制

`test/native-construction/qwen36_vision_1e_layer0.cu` 通过现有严格权重绑定读取 norm1/norm2、QKV、attention output、fc1、fc2 的权重和 bias 共 12 个 tensor，调用真实生产 Block 公共入口。CPU 从同一固定原始 BF16 输入独立计算 Norm1、QKV、二维位置 RoPE、非因果 attention、输出投影、Residual1、Norm2、FC1、GELU、FC2 和 Residual2，未消费 GPU 中间值。每个 4、8、16、64 token 测试均运行 seed 1 和 seed 2。

CPU 一条链采用 FP64 数学计算；另一条链在各阶段执行 BF16 舍入，但采用 FP64 累加，**仅为 BF16 语义近似，不能声称精确模拟生产 FP32/cuBLAS 归约**。现有比较不足以构成完整 BF16 语义验收。严格绑定成功和实际运行并不等价于对 12 个 tensor 的设备位模式逐元素回读；后者尚未验证。测试使用合成固定输入，并非图像 patch embedding 全链。

## 全块最终输出

下表比较 CPU BF16 舍入近似链与生产 Block；误差为绝对误差，全部 GPU 输出 NaN/Inf 数均为 0。每格为 max / RMSE。相对误差采用 `abs(gpu-ref)/abs(ref)`，参考值为零且差异非零记为无穷；完整数据见 JSON 和日志。

| 网格 | seed 1 max / RMSE | seed 2 max / RMSE |
|---|---:|---:|
| 2×2 | 0.0009765625 / 0.0000148289 | 0.015625 / 0.000657774 |
| 2×4 | 0.0078125 / 0.0000959674 | 0.0078125 / 0.0000996700 |
| 4×2 | 0.0078125 / 0.000218990 | 0.00390625 / 0.0000901316 |
| 4×4 | 0.03125 / 0.00217663 | 0.03125 / 0.00203074 |
| 8×8 | 0.0625 / 0.00162758 | 0.125 / 0.00193669 |

8×8 seed 2 的 FP64 数学参考最大绝对误差为 0.08371565807，RMSE 0.004999063115；此结果不能与 BF16 近似链混为一谈。各输入完整的 max、RMSE、mean absolute、relative、非有限计数和最大差位置见 `grid_<h>_<w>_<seed>.log` 及 JSON。没有用单一宽松阈值宣布数值通过。

## 8×8 seed 2 异常复现与分阶段观察

执行 `/tmp/neurx_vision_phase1_1e/trace_v2 /app/shuwen/model/Qwen3.6-35B-A3B 8 8 2`。最终最大差位于扁平 index 35725：CPU BF16 近似值 -2.90625，生产 Block -3.03125，差 0.125；重复运行同一输入可复现。下表 GPU 中间值来自**测试专用重放**（生产算子及测试端残差），不是直接观测生产 Block 内部中间张量；重放最终输出与公共入口逐元素一致。

| 阶段 | max absolute | 最大差 index | RMSE |
|---|---:|---:|---:|
| Norm1 | 0.015625 | 12666 | 0.000065235 |
| Attention output projection | 0.0625 | 35725 | 0.000577966 |
| Residual1 | 0.125 | 35725 | 0.000791163 |
| Norm2 | 0.0625 | 72075 | 0.00132298 |
| MLP | 0.03125 | 4099 | 0.00148417 |
| Residual2 | 0.125 | 35725 | 0.00193669 |

在 index 35725，attention 投影 CPU 近似值 -9.4375、重放值 -9.5，输入为 0.40625；相加得到 -9.03125 和 -9.09375，均位于 BF16 舍入中点，分别舍入为 -9 和 -9.125。此解释定位了 Residual1 差异放大的舍入机制，但 **attention 投影处原始差异的根因及误差可接受性仍未关闭**。没有直接生产内部 trace，也没有为全部十组记录 QKV、RoPE、score、softmax、FC1、GELU、FC2 各阶段误差。

## 负对照、安全与性能

- 生产公共入口对越界层号、非法网格和错误输入长度三种输入均拒绝：`structural_rejections=3 expected=3`。这并不覆盖残差、权重布局和算子顺序等完整结构负对照。
- 使用仓库 `scripts/run_cuda_sanitizer.py` 实际运行 memcheck 与 initcheck，覆盖 2×2 seed 1、8×8 seed 1；四次均为 `ERROR SUMMARY: 0 errors`。日志 `/tmp/neurx_vision_phase1_1e/{memcheck,initcheck}_{small,large}.log`。这不代表其余测试输入或完整结构安全均已验收。
- 预热 3 次、同步后主机端测量 10 次的全块延迟，单位 ms：2×2 median 46.9595、mean 52.6426；2×4 median 43.1107、mean 44.5644；4×4 median 44.0117、mean 44.0294；8×8 median 48.8698、mean 50.4868。日志 `bench.log`。这些数字包含主机调度、权重读取、分配及传输，不是 CUDA event kernel 时间；4×2 未独立测量。`cudaMemGetInfo` 仅记录前后设备空闲显存，不是峰值；显存峰值 NOT VERIFIED。性能基线仅为部分观察，完整验收 NOT VERIFIED。

## 自动化与剩余工作

`make qwen36-vision-layer0-acceptance` 构建于指定临时目录，运行十组全块比较和三项输入负对照；门禁解析实际指标，失败返回非零，在验收条件未齐时明确返回 NOT VERIFIED（退出码 2），不会把有限输出直接标为 PASS。机器可读结果见同名 JSON；sanitizer 与 benchmark 本次单独执行，不由此门禁覆盖。

仍需建立精确 FP32/BF16 算子语义 CPU 链、全部网格的逐阶段指标及有依据的验收契约；对上述 attention 投影差异作隔离解释；补足完整结构负对照、实际设备权重位模式回读、生产残差可观测性、所有验收用例的 sanitizer 覆盖、真正的峰值显存和设备计时，以及文本推理回归。现有证据支持生产入口在指定样本上可运行，尚不足以关闭功能或数值验收。

## 历史 Phase 1.1-E Closure：投影隔离与新增安全结果

本轮在 `main`、HEAD `2c8934d74bec41aed751599446b92def081d5322` 开始，保留原工作区修改；未修改生产 kernel、模型或 S 编译器，也未提交 Git commit。新增诊断 `test/native-construction/qwen36_vision_1e_closure_projection.cu`，新构建和日志位于 `/tmp/neurx_vision_phase1_1e_closure/`。先前 B5、C3、D2 报告的未关闭债务继续有效。

### 目标投影四组同输入实验

8×8 seed 2，token 31、channel 13、index 35725。CPU 从原始输入独立产生 AV；GPU AV 使用测试专用重放调用生产 QKV、RoPE 和 Attention kernel，**不是从生产 Block 内部直接导出的 buffer**。重放完整最终结果与公共 Block 输出逐元素一致。`av_token31.csv` 保存目标 token 全部 1152 个 CPU AV、GPU AV、权重和差值；147 个 AV 元素不同，最大 AV 绝对差 0.00390625。

| 同一投影输入 | 独立 CPU FP64 点积加 bias | CPU BF16 RNE | 生产公开投影输出 |
|---|---:|---:|---:|
| CPU AV | -9.46836791941314 | -9.4375 | -9.4375 |
| GPU 重放 AV | -9.4689039917138871 | -9.5 | -9.5 |

真实 bias 为 -2.890625，BF16 中点为 -9.46875。`sum(w*(GPU_AV-CPU_AV)) = -0.00053607230074703693`，绝对传播和 `sum(abs(w*delta)) = 0.0022589724976569414`。在 FP64 隔离计算中，AV 变化使投影从中点上侧跨到下侧；同一输入下本目标元素的 CPU 舍入值与生产投影一致。投影权重方向取 `[output,input]`，本实验未发现该目标点的布局或 bias 错误；这不构成对所有生产权重的完整审计。

CPU 顺序 FP32 加 bias 分别为 -9.4683704376220703 和 -9.4689064025878906；另一个独立 cuBLAS PEDANTIC 重放的 pre-bias 分别为 -6.5777430534362793 (`0xc0d27cdf`) 和 -6.578279972076416 (`0xc0d28145`)，bias 后分别为 -9.4683685302734375 (`0xc1177e70`) 和 -9.4689044952392578 (`0xc11780a2`)，最终分别舍入到 -9.4375 和 -9.5。此案例中 FP32 归约差异没有使结果跨越中点；并不能推断其他点的情况。cuBLAS 重放并非生产投影内部 pre-bias buffer 的直接回读，生产内部 FP32 阶段仍未观测。原始日志 `projection_dump.log`。

该证据解释了本目标点的 0.0625 投影差异及后续已记录的 BF16 中点放大机制，尚未证明 AV 上游每个阶段符合数值契约，也未证明不存在其他生产缺陷。没有发现已确认的生产 CUDA 缺陷。

### 代表性安全检查与门禁

使用 `scripts/run_cuda_sanitizer.py` 对生产 Block 的 2×2 seed 1、4×4 seed 2、8×8 seed 1、8×8 seed 2、2×4 seed 1 分别执行 memcheck 和 initcheck，共 10 次；每次进程退出 0，均报告 `ERROR SUMMARY: 0 errors`。2×2 是当前空间合并约束下的最小有效网格；未验证接口允许的最大 1024-token 边界。原始日志在 closure 临时目录的 `{memcheck,initcheck}_<h>_<w>_<seed>.log`。这些是代表性实际检查，不构成所有形状的安全证明。

既有 `make qwen36-vision-layer0-acceptance` 本轮重新运行，make 退出码 2；日志 `gate_run.log`。它执行原有十组最终输出比较和三项非法参数拒绝，未自动运行本轮投影隔离、上述 sanitizer 或七项结构突变；门禁不能据此宣称这些项目全面通过。

| 验收项 | 状态 | 范围 |
|---|---|---|
| Attention Projection Root Cause | NOT VERIFIED | 目标点上游 AV 跨中点已解释；生产内部 pre-round 未直接观测、全范围未验收 |
| Full Layer 0 Functional Integration | NOT VERIFIED | 十组公共入口成功、结构检查不完整 |
| Full Layer 0 Numerical Acceptance | NOT VERIFIED | 逐阶段契约及精确 FP32/BF16 诊断链缺失 |
| Production Block Interface | NOT VERIFIED | 真实入口已运行，完整接口及错误传播未验收 |
| Production Residual | NOT VERIFIED | 测试重放与公共输出一致，生产内部残差未直接观测 |
| Weight Binding | NOT VERIFIED | 12 个 tensor 已使用，完整 raw/binding 审计未完成 |
| Production Device Readback | NOT VERIFIED | 没有实际生产 buffer 的回读 |
| Integrated Negative Controls | NOT VERIFIED | 三项非法参数被拒；要求的七项结构突变未接入门禁 |
| CUDA Memory Safety | NOT VERIFIED | 上述十次代表性 sanitizer 零错误，最大边界和完整门禁未覆盖 |
| Performance Baseline | NOT VERIFIED | 已有 host wall time；CUDA events、分项计时与真正峰值显存缺失 |
| Text Inference Regression | NOT VERIFIED | 沿用 B5 未关闭债务，本轮未重新执行 |
| Phase 1.2 Readiness | BLOCKED | 必要结构检查和完整生产数值观测尚未关闭 |

Reference A 为独立 FP64 数学链，Reference B 为 BF16 逐阶段舍入/FP64 累加近似链；本轮只增加投影处的 FP32 诊断，**完整 Reference C 尚未建立**。没有完成全部阶段的形状、分位数、ULP 和误差契约，也没有 CUDA event 时间、权重加载/H2D/分配分项计时或进程采样显存峰值。因推进条件未全部满足，本轮未运行 2、4 或 27 层，也未生成 Phase 1.2 完成报告。

下一步先补全实际生产 buffer 观测和七项结构负对照，将 FP32/BF16 参考与各阶段指标接入现有门禁，再判断能否运行独立连续层测试。完整 Vision Encoder 在多层之后仍需验证 patch/position embedding、merger 与文本侧的视觉特征接入，再以真实图像、可重复预处理和端到端问答做回归；这些尚未完成。


## 生产观测与连续层推进：本轮结果

本轮开始于 `main`、HEAD `2c8934d74bec41aed751599446b92def081d5322`，保留已有修改及未跟踪文件；未改 checkpoint、S 编译器或创建 commit。实现为 `backend/platform/cuda/qwen35_vision_observer.h` 与生产 Block、Norm、Attention、MLP、Projection 中的调用点。线程局部 observer 默认空，未选择时不发生新增设备回读或同步；开启时通过同步 `cudaMemcpy` 在 buffer 生命周期内读取。回调提供 layer、operator、stage、二维行列和 FP32 数据，支持按 stage 选择；目前尚不支持 token/channel 子范围、任意 stream、完整 dtype/stride/bit metadata 或全部要求阶段，因此**统一观测接口尚未完成**。已接入生产 Norm input/weight/bias/output、Projection input/weight/bias/GEMM pre-bias/output、RoPE output 和 AV output；Norm 统计量、bias pre-round、QK/softmax、GELU 和 residual 预舍入等仍未直接观测。RoPE/AV 当前 operator 标签为空，不能冒充完整 operator 过滤。

`test/native-construction/qwen36_vision_observer.cu` 首次运行前缺少接口的编译失败记录为 `observer_red.log`；实现后实际调用同一生产 Block，在 2×2、4×4、8×8、16×16 固定输入上分别执行 observer disabled/enabled。12 个实际生产设备 weight/bias buffer 与 binding 原始 BF16 展开逐元素比较均为 0 mismatch，observer enabled/disabled 的最终输出逐元素一致。此测试未独立解析 checkpoint raw bytes、计算 SHA-256 或核验 safetensors offset，不能判定完整权重绑定审计 PASS。

通过仓库 sanitizer 脚本对上述四组、每次都运行 disabled/enabled，分别执行 memcheck 和 initcheck：八次退出码均 0、`ERROR SUMMARY: 0 errors`。日志 `/tmp/neurx_vision_acceptance_integration/observer_{memcheck,initcheck}_{2_2,4_4,8_8,16_16}.log`。8×8 为该测试的固定输入，不是前述 seed 2；最大 1024-token 边界亦未覆盖。

已从当前源码构建真实文本推理程序，固定 prompt `Explain how a seed germinates.`，greedy 4 token，退出 0，输出 `Seed germination is`，TTFT 22.1488 s，decode 0.982568 tokens/s，程序输出 tracked device bytes 12143819552。该值不是进程显存峰值；程序未报告输入/输出 token IDs 和全量 logits 的 NaN/Inf，故完整文本回归 **NOT VERIFIED**，此结果只证明该固定输入运行并产生文本。日志 `text_stdout.log` 和 `text_stderr.log`。

现有门禁 `make qwen36-vision-layer0-acceptance` 已加入生产权重回读及 observer 开关输出一致性测试；本轮 make 实际退出 2，单独调用 Python 脚本也实际退出 2。`gate.log`、`direct_gate.log` 和 `acceptance.json` 位于上述临时目录。门禁尚未接入三条完整参考、七项结构负对照、BF16 oracle 或 sanitizer；不得把设备回读的局部通过当作 Layer 0 总体验收。Reference C、逐阶段数值契约和完整结构负对照仍未建立，旧的 B5/C3/D2 债务保留。

| 本轮项目 | 状态 |
|---|---|
| 部分生产设备权重回读 | PASS：12 个 binding 展开与设备实际值逐元素一致，四个网格 |
| 完整统一生产观测 | NOT VERIFIED：仅部分阶段和整 tensor 选择 |
| 完整 checkpoint/binding/device 权重审计 | NOT VERIFIED：缺独立 raw、SHA-256、offset 核对 |
| 七项集成结构负对照 | NOT VERIFIED：尚未实现 |
| 完整 Reference C | NOT VERIFIED：尚未实现 |
| Layer 0 完整验收 | NOT VERIFIED |
| Phase 1.2 功能推进 | BLOCKED：必要结构检查未完成 |
| 连续层 | 0 层；未执行 2、4、27 层测试 |
| 真实生产缺陷 | 未发现已确认缺陷 |
| 文本推理 | 固定提示运行成功；完整回归 NOT VERIFIED |

下一步优先完善观测范围和七项注入式结构负对照，并将其和独立 FP32/BF16 链实际接入门禁；条件满足后从小网格独立 CPU/GPU 连续传播开始 2、4、27 层。完整 Vision Encoder 还需要 patch 和位置嵌入、全部 block、Patch Merger、图像预处理与语言模型视觉 token 接入，以及真实图片问答端到端验证；这些工作尚未完成。
