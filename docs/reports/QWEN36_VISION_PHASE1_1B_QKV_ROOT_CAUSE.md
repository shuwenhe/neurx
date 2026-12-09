# Qwen3.6 Vision Phase 1.1-B：Norm 1 与 QKV 精度调查

2026-12-09。**Norm 1 和 QKV 独立数值验收：NOT VERIFIED。** 下列结果是单一固定输入的诊断，不是完整 Layer 0 验收。

## Git 和环境

开始时分支 `main`，HEAD `2c8934d74bec41aed751599446b92def081d5322`，工作区干净。请求给出的 `1071de1c` 是当前 HEAD 的直接父提交；新提交包含先前两份报告和 Phase 1.1 probe。未重置、切换分支或修改已有文件。RTX 4060 Ti，驱动 580.159.03，NVCC 12.0.140，运行时 cuBLAS 120002。新二进制与完整日志均位于 `/tmp/neurx_vision_phase1_1b/`；生产 CUDA 和 S 编译器未改动。

## 实际实现契约与限制

checkpoint tensor 为 BF16，绑定代码将其展开成 float 向量。Norm kernel 的输入、gamma、beta、mean、方差累加以及 affine 运算均为 FP32，输出转换为 BF16 round-to-nearest-even 后以 float 存储。构建使用 `--fmad=false`；`rsqrtf` 是设备函数，不能假设与 CPU `1/sqrtf` 位级相同。生产源码无法直接提供统计中间值，当前仅测 CPU 值和生产最终输出，尚未独立对照 GPU mean、variance、invstd、normalized 和 affine。

投影通过 `round_bf16` 将 float 输入和权重先舍入到 BF16 表示，再以 FP32 存储；调用 `cublasSgemm`、`CUBLAS_PEDANTIC_MATH`，FP32 数据、FP32 输出，`op(W)=T`、`op(X)=N`，输出与 `[row,channel]` 对应；bias 在 GEMM 后的单独 CUDA kernel 加到 FP32 结果上，然后 BF16 RNE。没有 bias 融合进 GEMM；诊断重复相同 API 和模式取得 GEMM 中间值，生产接口只暴露最终输出。cuBLAS 内部选用算法及规约顺序未由 API 确认；不声称已精确还原。FP32 PEDANTIC math 是所调用的计算模式，不意味着 CPU 顺序求和或禁用内部实现中的所有融合。block 两次残差各作 BF16 舍入；attention 的 RoPE、score、softmax 权重和 attention 输出有额外 BF16 舍入；MLP 投影输出和 GELU 输出分别 BF16 舍入。

## Norm 1

CPU 在四行固定输入上以 FP32 顺序计算 mean、方差、`1/sqrt`、affine 和 BF16 RNE；生产 CUDA 最终 BF16 4608 个元素完全一致。CPU 统计值：

| 行 | mean | variance | invstd |
|---:|---:|---:|---:|
| 0 | -0.001010470907 | 0.3356547058 | 1.72604835 |
| 1 | 0.000149197047 | 0.3360067606 | 1.725143909 |
| 2 | -0.000434027781 | 0.33619982 | 1.724648595 |
| 3 | 0.0007256402168 | 0.3362356424 | 1.724556565 |

先前 FP64 数学参考不作 BF16 输出舍入，因而与 BF16 CUDA 最终输出存在量化误差；FP64 计算后 BF16 舍入在该输入上恰好与 CUDA 完全一致。这只说明该输入的舍入结果一致，不能说明中间 FP32/FP64 运算相同，也不能推广到全部输入。

## QKV 定位

Norm CPU/GPU 输出逐元素一致，展开后的 FP32 little-endian 字节 SHA256 同为 `038ea283019c3ddd4e4e91629aa1fd522f2980b11b9517b1e1bd18b982a04fac`。QKV 权重 SHA256 `c234340e8fb0cf0e323a41d2d76f28ef4083adb97766872f796636bd40917af4`，bias SHA256 `481d66371fa6702f9cc2bb4529599a5252e6b9106314d47724a6728798ba56ec`。二者从同一严格检查的 checkpoint 读取并传给生产与诊断，未单独回读 GPU 检查每个元素。诊断独立 cuBLAS 调用得到的 pre-bias FP32 结果经 bias 与 BF16 舍入，和生产投影 13824 个最终元素一致，因此捕获结果适用于本次运行。

原报告误差 `0.000244140625` 位于 row 3、全局 channel 3245（V 的局部通道 941）：CPU double 累加加 bias 为 `0.05236814922`；GPU cuBLAS FP32 加 bias 为 `0.05236817151`。相邻 BF16 值是 `0.05224609375` 与 `0.05249023438`，中点 `0.0523681640625`。两值落在中点两侧，因此分别舍入到两个相邻 BF16 值，间距恰为 `0.000244140625`。差异在 **GEMM 累加及 bias 后、BF16 转换之前**已存在；符合不同精度/规约导致跨越舍入中点的解释。具体 cuBLAS 内部指令和求和树未确定，不能归咎于某条具体指令。

同一 BF16 输入下，GPU BF16 输出对 FP64 未舍入数学结果的指标：

| 分量 | Max abs | Max relative | RMSE | Mean abs | NaN / Inf |
|---|---:|---:|---:|---:|---:|
| Q | 0.0296241427 | 0.01705179126 | 0.003315965436 | 0.002082911036 | 0 / 0 |
| K | 0.0224568676 | 0.003838781667 | 0.002558078449 | 0.001563791752 | 0 / 0 |
| V | 0.006653201446 | 0.00384648496 | 0.0007566007101 | 0.0004530644429 | 0 / 0 |

每项 4×1152；相对误差以参考绝对值为分母，零对零为 0、零对非零为 infinity；本次零参考数 0。CPU 串行 FP32 和 cuBLAS 的 pre-round 最大绝对差依次为 Q `1.049041748e-05`、K `8.583068848e-06`、V `2.026557922e-06`。与生产 BF16 结果不一致的元素分别为 1、3、1。注意 Q 的最差绝对误差发生在接近零的值，K 的串行 FP32 结果在 BF16 中点；不能仅凭最大相对误差评价。该单次分布不构成可推广容差。

## 复现与 Sanitizer

```sh
mkdir -p /tmp/neurx_vision_phase1_1b
nvcc -std=c++17 -O2 -lineinfo -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -Xcompiler=-ffp-contract=off -arch=sm_89 test/native-construction/qwen36_vision_phase1_1b_qkv.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp src/runtime/model/mapped_weight_store.cpp -lcrypto -lcublas -o /tmp/neurx_vision_phase1_1b/probe
/tmp/neurx_vision_phase1_1b/probe /app/shuwen/model/Qwen3.6-35B-A3B
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- /tmp/neurx_vision_phase1_1b/probe /app/shuwen/model/Qwen3.6-35B-A3B
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- /tmp/neurx_vision_phase1_1b/probe /app/shuwen/model/Qwen3.6-35B-A3B
```

两次正常运行日志逐字一致。memcheck 与 initcheck 均执行并输出 `ERROR SUMMARY: 0 errors`，覆盖本 probe 的固定输入。完整日志为 `/tmp/neurx_vision_phase1_1b/{build,run1,run2,memcheck,initcheck}.log`。构建警告来自把旧 probe 的 `main` 重命名后缺少显式 return；该函数在新程序中未调用，应在后续将共享参考拆成头文件，消除警告。

## 尚未解决 / 验收标准

尚无经过充分依据和边界样本检验的 FP64、FP32 和 BF16 各自容差，因而未设 PASS 阈值；绝不能把本样本观察到的最大值直接当验收标准。GPU Norm 中间统计量、affine 的逐项比对，input/weight/bias GPU 回读、BF16 转换 tie 测试、完整误差分布、pre-round FP32 全量指标与更广输入集尚未完成。当前 FP32 CPU 使用顺序加法，不能精确模拟 cuBLAS 并行规约；其差异必须与实现错误区分。下一步应先补齐上述可观测性和舍入边界测试，再根据浮点误差界、BF16 ULP 及中点附近情况分别制定验收，重复 Sanitizer 后再判断 Norm/QKV 是否可验收。

## B2：Norm 中间值与设备回读（2026-12-09）

**状态：Norm 1 NOT VERIFIED；QKV NOT VERIFIED。** 基线 `main` / `2c8934d74bec41aed751599446b92def081d5322`；开始时本报告和 B1 probe 为未跟踪文件，已保留。本次新增 `test/native-construction/qwen36_vision_phase1_1b2_probe.cu`，在 `/tmp/neurx_vision_phase1_1b2/` 构建。未修改生产代码、S 编译器或已有构建产物。

### 权重回读

对四个 Layer 0 BF16 tensor，使用 store 描述符的 shard 和绝对 offset 从文件独立读取原始字节，并与 binding copy 逐元素比较；分别展开为 FP32，上传测试专用设备缓冲区、回读并逐元素比较。四项 raw/binding、host FP32、device/readback 不一致数均为 0。布局均为连续 row-major。QKV 逻辑形状 `[3456,1152]`，投影时通过 cuBLAS transpose 使用，不在上传时转置；本测试本身不检验 cuBLAS 读入后的内部布局。偏移来自同一个 store 描述符，而不是独立解析 safetensors header，故尚不能独立证明描述符所指 offset 的正确性；设备回读覆盖测试专用上传缓冲区，不能观测生产函数内部的实际分配。

| Tensor | shape | shard 内绝对字节 offset | 原始 BF16 SHA-256 |
|---|---|---:|---|
| norm1.weight | 1152 | 562910320 | `894279929ac25881557367cf9c808df205cad45209808726ae08e13297c7c238` |
| norm1.bias | 1152 | 562908016 | `9c70e8f2dbb9a17b790889da3052f2e878d8d874da320f06f0e0dc042d7bed92` |
| qkv.weight | 3456×1152 | 554934480 | `66478ef9acf7c78bf7b3ff52e9dd05db69037d8b2aea04b03f05839ae27e3a89` |
| qkv.bias | 3456 | 554927568 | `d6859a851d371f06041acea584735967a452064e861f5fc43e1ca476167f2a82` |

均在 `model-00002-of-00026.safetensors`；设备回读 FP32 SHA-256 及完整记录见 `/tmp/neurx_vision_phase1_1b2/run1.log`。

### Norm 中间值

CPU 和测试 CUDA kernel 分别从同一固定原始输入和真实权重计算；测试 kernel 仿照生产运算顺序，以获得生产实现不可见的中间值，并验证其最终输出与生产 4608 元素逐个一致。它不是直接插桩生产 kernel，中间统计量仍是独立诊断 kernel 的观测，不能声称直接测得生产内部寄存器。

| 阶段 | shape | Max abs | Max rel | RMSE | Mean abs | NaN / Inf |
|---|---|---:|---:|---:|---:|---:|
| Mean | 4 | 0 | 0 | 0 | 0 | 0 / 0 |
| Variance | 4 | 0 | 0 | 0 | 0 | 0 / 0 |
| InvStd | 4 | 1.192092896e-7 | 6.912460394e-8 | 1.032382731e-7 | 8.940696716e-8 | 0 / 0 |
| Normalized | 4×1152 | 1.192092896e-7 | 1.322422729e-7 | 6.581816678e-8 | 4.454653259e-8 | 0 / 0 |
| Gamma × normalized | 4×1152 | 4.768371582e-7 | 2.218512869e-7 | 6.445162709e-8 | 2.204425215e-8 | 0 / 0 |
| Bias addition | 4×1152 | 4.768371582e-7 | 8.1509557e-5 | 6.527180025e-8 | 2.203188387e-8 | 0 / 0 |
| BF16 output | 4×1152 | 0 | 0 | 0 | 0 | 0 / 0 |

相对误差为绝对差除以参考绝对值；零对零记 0，零对非零记 infinity。本次 zero-reference 计数均为 0。CPU 用 `1/sqrtf` 而 GPU 用 `rsqrtf`；从 invstd 开始出现差异与这两个操作的不同舍入路径一致，但未做逐 ULP 证据以证明每项差异的唯一原因。最终 BF16 一致 **不意味着**所有中间阶段相同。

### QKV、契约与未完成项目

上一节的 V row 3、channel 3245 保持为 FP64 与 cuBLAS 跨 BF16 中点案例。B1 日志按 Q/K/V 给出 FP64、串行 FP32 和独立 cuBLAS 的部分指标与不同元素数量，但尚未建立全部 13824 元素的 BF16 ULP 直方图、FP32 pre-round 全分布或多固定 seed；也没有四种参考模式全阶段完整指标。cuBLAS 内部归约顺序仍不可见。

本次未建立充分依据的 Norm FP32、Norm BF16、QKV FP32、QKV BF16 验收容差，因此不以单一样本的观测误差当阈值，也不宣布 PASS。应增加 BF16 中点/零/符号边界、多个固定种子、基于每项误差界和 ULP 的阶段契约，独立解析 checkpoint 元数据，并获取生产路径设备缓冲的可观测证据。

### 运行与 Sanitizer

```sh
mkdir -p /tmp/neurx_vision_phase1_1b2
nvcc -std=c++17 -O2 -lineinfo -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -Xcompiler=-ffp-contract=off -arch=sm_89 test/native-construction/qwen36_vision_phase1_1b2_probe.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp src/runtime/model/mapped_weight_store.cpp -lcrypto -lcublas -o /tmp/neurx_vision_phase1_1b2/probe
/tmp/neurx_vision_phase1_1b2/probe /app/shuwen/model/Qwen3.6-35B-A3B
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- /tmp/neurx_vision_phase1_1b2/probe /app/shuwen/model/Qwen3.6-35B-A3B
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- /tmp/neurx_vision_phase1_1b2/probe /app/shuwen/model/Qwen3.6-35B-A3B
```

B2 普通运行两次日志逐字一致。B2 Norm/回读 probe 与 B1 QKV probe 均分别运行 memcheck、initcheck 各两次，八次均实际报告 `ERROR SUMMARY: 0 errors`；日志存于 `/tmp/neurx_vision_phase1_1b2/`。覆盖范围仅是两个 probe 及当前固定输入。B2 使用 B1 既有 `/tmp/neurx_vision_phase1_1b/probe` 进行 QKV 检查，其构建命令见上一节。新测试包含旧 probe 时仍有重命名 `main` 的编译警告，详见 build.log。

### B2 补充：四组固定输入与 QKV 分布

本轮重新检查 `main` / `2c8934d74bec41aed751599446b92def081d5322`，保留已有未跟踪文件。新增 `test/native-construction/qwen36_vision_phase1_1b2_qkv_distribution.cu`，以 `((i*37+13+seed*53)%257-128)/128` 生成固定 BF16 输入，seed 为 0、1、2、3；每组 4×1152，真实 Layer 0 权重。每个 seed 的两次运行日志逐字一致。比较为串行 CPU FP32 QKV 最终 BF16 对生产输出；CPU 使用 CPU Norm 输出，生产使用 GPU Norm 输出，因此 seed 1、2 的分布包含前一阶段的输入差异，不能视为隔离 GEMM 的误差。独立 cuBLAS 中间结果按 bias 与 BF16 舍入后，与生产 QKV 对所有 seed 均逐元素一致。

每分区 4608 项。下表为 CPU FP32 与生产 BF16 的按 BF16 编码顺序距离计数，0 ULP 的比例为 `(4608-差异项)/4608`：

| seed | Q ULP 直方图 | K ULP 直方图 | V ULP 直方图 | CPU/GPU Norm 输出差异数 |
|---:|---|---|---|---:|
| 0 | 0:4607, 38:1 | 0:4605, 1:3 | 0:4607, 1:1 | 0 |
| 1 | 0:4608 | 0:4608 | 0:4604, 1:4 | 1 |
| 2 | 0:4608 | 0:4606, 1:2 | 0:4606, 1:2 | 1 |
| 3 | 0:4607, 1:1 | 0:4608 | 0:4603, 1:5 | 0 |

seed 0 的 Q 38 ULP 位于 row 2、channel 625：CPU `-5.781650543e-6`，GPU `-6.914138794e-6`，绝对差 `1.132488251e-6`；接近零处 ULP 小，不宜使用统一 ULP 阈值。原 FP64 案例 seed 0、V row 3/channel 3245 仍可复现。seed 1 Norm 差异为 index 2558：CPU `-2.771615982e-6`、GPU `-2.756714821e-6`；seed 2 为 index 1855：CPU `-0.0009841918945`、GPU `-0.0009918212891`。这两项尚未以中间 trace 定位，故 Norm 1 不可因 seed 0 完全一致而判 PASS。

Q/K/V 分区的 FP32 pre-round 最大绝对差、BF16 最大误差、位置、FP64 数学参考指标、完全相同比例和非有限数，见 `/tmp/neurx_vision_phase1_1b2/seed_{0,1,2,3}.log`；其中 seed 1、2 的 CPU/GPU 输入不同，pre-round 差也非纯规约差。CPU FP64 数学参考以 CPU Norm BF16 输入计算、FP32 参考为串行累加、独立 cuBLAS 使用 GPU Norm 输入；生产输出与独立 cuBLAS 最终值比较。cuBLAS 内部算法和规约顺序仍不可见。误差分布未覆盖 FP32 ULP、分位数或所有基准对的 BF16 ULP，数值验收阈值仍无充分依据，Norm 与 QKV 仍为 **NOT VERIFIED**。

构建及运行：

```sh
nvcc -std=c++17 -O2 -lineinfo -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -Xcompiler=-ffp-contract=off -arch=sm_89 test/native-construction/qwen36_vision_phase1_1b2_qkv_distribution.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp src/runtime/model/mapped_weight_store.cpp -lcrypto -lcublas -o /tmp/neurx_vision_phase1_1b2/qkv_distribution_v2
/tmp/neurx_vision_phase1_1b2/qkv_distribution_v2 /app/shuwen/model/Qwen3.6-35B-A3B 1
```

最新 v2 程序 seed 1 的 memcheck 和 initcheck 各运行两次，均 `ERROR SUMMARY: 0 errors`；见 `/tmp/neurx_vision_phase1_1b2/distribution_v2_*check*.log`。旧版本的四个 seed 均重复一次且输出逐字一致；v2 只新增 Norm 差异打印，对 seed 1、2 运行并记录具体位置，尚未重新运行全部 seed 的重复性测试。未覆盖现有 CUDA 产物。下一步应在相同精确输入下隔离 QKV、扩充误差分布并对 seed 1/2 的 Norm 舍入点进行 trace，随后依数学误差界、FP32 ULP、BF16 中点距离制定独立的阶段验收标准。
