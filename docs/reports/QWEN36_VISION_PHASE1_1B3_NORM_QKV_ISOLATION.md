# Qwen3.6 Vision Phase 1.1-B3：Norm 与 QKV 隔离诊断

2026-12-09。**Norm 1：NOT VERIFIED；QKV：NOT VERIFIED；Attention：NOT STARTED；MLP：NOT STARTED；Full Layer 0：NOT VERIFIED。** 尚不建议进入 Phase 1.1-C 验收：本阶段要求的全部输入、误差分布与数学验收契约尚未完成。

## 基线与环境

开始时 `main`，HEAD `2c8934d74bec41aed751599446b92def081d5322`；保留 B/B2 的四个未跟踪诊断和报告。NVIDIA RTX 4060 Ti、驱动 580.159.03、NVCC 12.0.140、cuBLAS 120002；新构建及完整日志位于 `/tmp/neurx_vision_phase1_1b3/`。未改生产 CUDA、S 编译器，未覆盖已有构建产物。

## Norm 差异轨迹

CPU 与测试专用 CUDA trace 从相同 BF16 输入独立计算，CUDA trace 最终结果与生产 Norm 输出逐元素对照。`--fmad=false`、host `-ffp-contract=off`。trace 是复现生产计算顺序的测试 kernel，并非生产寄存器直接采样。两个目标点如下；完整 FP32 十六进制位模式、输入、gamma、beta、减法和逐阶段结果见 `norm_1.log`、`norm_2.log`，seed 0 和 3 日志作为对照。

| seed / index | mean CPU/GPU | variance CPU/GPU | invstd CPU / GPU | affine CPU / GPU | BF16 CPU / GPU |
|---|---|---|---|---|---|
| 1 / 2558 | `0xba9aaaab` / 同 | `0x3eabf915` / 同 | `0x3fdcdbc8` / `0x3fdcdbc9` | `0xb6398000` / `0xb6394000` | `0xb63a` / `0xb639` |
| 2 / 1855 | `0x39d1c71c` / 同 | `0x3eabf45b` / 同 | `0x3fdcded1` / `0x3fdcded2` | `0xba817ffc` / `0xba818000` | `0xba81` / `0xba82` |

两例首次不同出现在 invstd：CPU 使用 `1/sqrtf`，CUDA 使用 `rsqrtf`，结果相差一个 FP32 ULP；相同 mean、variance 和 input-minus-mean 经过各自 invstd 后，normalized 和乘 gamma 的位模式随后不同。该观察定位到两个运算路径的结果差异，并不证明所有实现或输入均只有一个 ULP。

seed 1 的相邻 BF16 为 `-2.7716159820556641e-6` 和 `-2.7567148208618164e-6`，中点 `-2.7641654014587402e-6`；CPU affine 恰为中点，CUDA 高于中点 `3.7252902984619141e-9`。seed 2 的相邻 BF16 为 `-0.0009918212890625` 和 `-0.00098419189453125`，中点 `-0.000988006591796875`；CPU affine 高于中点 `4.6566128730773926e-10`，CUDA 恰为中点。RNE 的偶数规则因此使最终输出不同；这不是仅凭输出不同推断 rsqrt 的结论。

## BF16 RNE 边界测试

独立 `qwen36_vision_phase1_1b3_bf16_rne.cu` 对 16 个 FP32 位模式比较 CPU 位运算与 CUDA `__float2bfloat16_rn`：正负零、正负中点、两种 tie-to-even、最小正规数边界、次正规数中点和中点两侧。结果 16/16 一致，两次运行逐字一致。CPU 和 GPU 共同一致并不足以独立证明每个预期值；需要增补手工预期表、NaN/Inf 和更广范围后才可当作完整边界验收。

## 相同输入 QKV 隔离

`qwen36_vision_phase1_1b3_qkv_isolation.cu` 对 seed 0–7 每个执行两种模式：mode 0 将 CPU Norm BF16 输出同时送入 CPU 和 GPU 投影；mode 1 将 GPU Norm BF16 输出同时送入 CPU 和 GPU 投影。每次记录相同输入的 CPU/GPU SHA256（见各 `qkv_<seed>_<mode>.log`），真实 BF16 QKV 权重 `[3456,1152]`，FP64 累加、串行 FP32 累加、独立 cuBLAS PEDANTIC FP32 和生产实现分别计算。独立 cuBLAS 结果经 bias 和 BF16 RNE 后，16 次均与生产最终输出逐元素一致。种子仅改变固定可复现输入的偏移，不是覆盖整个输入空间。

各次 Q/K/V 的 FP64 数学误差（最大绝对/相对、RMSE、平均绝对误差、NaN/Inf）、CPU FP32 与 cuBLAS pre-round 最大绝对误差、BF16 ULP 分布、完全一致比例及最大误差位置均在对应日志中。mode 0/1 的 seed 1 示例：Q/K 均 4608/4608 一致，V 为 4604/4608 一致，四项相差 1 BF16 ULP，FP32 pre-round 最大绝对差 `2.264976501e-6`。seed 0 原 FP64 中点案例 V row 3/channel 3245 仍保留。cuBLAS 内部规约树未知，串行 FP32 与其不要求逐位一致；pre-round 差异不能单独归因于具体 fused 指令。

**尚未完成**：FP32 ULP 直方图、P50/P90/P95/P99/P99.9、FP64 与 BF16 对所有组合的完整误差分布、输入的完整 BF16 位模式持久化、全零/交替正负/近零/高动态范围/中点附近五类输入，以及每个 dot product 的 `A_j`、BF16 中点距离和误差界计算。原输入 SHA256 和模型配置尚未对每个实验完整持久化；日志中的 SHA256 是投影输入。不能将现有结果作为完整的相同输入验收。

## 数学界和容差状态

对于 FP32 unit roundoff `u=2^-24` 与 `n=1152`，标准模型的 `gamma_n=nu/(1-nu)` 约 `6.867e-5`；在正确舍入、无溢出/下溢、适用的点积运算模型下，`gamma_n * sum_i |x_i w_i|` 可作为误差分析参考。bias 的 FP32 加法另有一次舍入，BF16 RNE 对有限正规值通常增加至多半个相邻间隔的量化误差；靠近中点时再小的前置误差也可能改变输出。该标准界不自动证明适用于 cuBLAS 的具体算法、次正规数或内部融合；本阶段尚未逐元素计算并验证它，**不是硬验收阈值**。没有根据单次观测设置宽容差或声称 PASS。

## 构建、重复与 Sanitizer

参考构建命令（另外两个 probe 使用同样 flags，RNE 只需自身 `.cu`）：

```sh
nvcc -std=c++17 -O2 -lineinfo -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -Xcompiler=-ffp-contract=off -arch=sm_89 test/native-construction/qwen36_vision_phase1_1b3_qkv_isolation.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp src/runtime/model/mapped_weight_store.cpp -lcrypto -lcublas -o /tmp/neurx_vision_phase1_1b3/qkv_isolation
/tmp/neurx_vision_phase1_1b3/qkv_isolation /app/shuwen/model/Qwen3.6-35B-A3B 1 0
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- /tmp/neurx_vision_phase1_1b3/qkv_isolation /app/shuwen/model/Qwen3.6-35B-A3B 1 0
```

Norm seed 1、隔离 QKV seed 1 mode 0 和 RNE 测试分别重复两次，日志逐字一致。每个程序使用 `scripts/run_cuda_sanitizer.py` 运行 memcheck 和 initcheck 各两次，12 次均报告 `ERROR SUMMARY: 0 errors`；其余 seed 未全部重复或逐一 sanitizer。复用旧 probe 头的构建产生旧 main 被重命名后的缺少 return 警告，见 build 日志；该函数未被调用。完整日志在 `/tmp/neurx_vision_phase1_1b3/`。

下一步完成上述缺失输入和全量指标，逐元素计算理论界并阐明适用范围；建立含中点敏感性和近零绝对误差的独立 Norm/QKV 契约，再进行多输入重复与 sanitizer。当前没有足够依据对任一模块给出 PASS。
