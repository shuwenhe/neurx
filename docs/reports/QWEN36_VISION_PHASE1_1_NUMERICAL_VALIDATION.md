# Qwen3.6 Vision Phase 1.1 — 独立数值验证进度

日期：2026-12-09。**Layer 0：NOT VERIFIED；本报告不是 PASS。**

## Git 基线和环境

开始时分支 `main`，HEAD `1071de1ccd81a80d74e1596fb0f0f1d7e3c76712`；已有未跟踪文件 `docs/reports/QWEN36_VISION_TRANSFORMER_PHASE1.md`，予以保留。RTX 4060 Ti 16 GiB，driver 580.159.03，NVCC 12.0.140；Compute Sanitizer 2022.4.1。未切换或创建分支，未修改生产代码、S 编译器或现有 CUDA 构建产物。

## 独立参考与数值契约

新增 `test/native-construction/qwen36_vision_phase1_1_probe.cu`，目前仅覆盖从固定 BF16 hidden-state 输入开始的 Norm 1 和连续 QKV。使用 checkpoint 的真实 BF16 权重、gamma、beta；CPU 使用自己的 double 均值、方差及矩阵乘法，不接收 GPU 中间结果，也不调用 PyTorch。输入是四行确定性合成 hidden state，**不是**从原始 patch 和位置编码独立计算的 Layer 0 输入。故它不是完整 Layer 0 reference。

FP64 数学模式在 Norm 和线性层不作中间 BF16 舍入；另一列使用 double 累加，并在每个算子输出作 round-to-nearest-even BF16。后者是一个诊断性近似，**不是完整的 BF16 算子语义参考**：NeurX 的 LayerNorm 实际使用 FP32 累加，投影通过 FP32 cuBLAS 累加和 bias 后舍入；FP64 累加在舍入边界可能与它们不同。精确重现 FP32 累加顺序、CPU/GPU attention 舍入和为每个阶段建立容差仍待完成。

相对误差定义为 `abs(actual-reference)/abs(reference)`；reference 为零且实际值也为零时贡献 0，不为零时为无穷大。输出同时计数零参考、非有限值；未设验收阈值，因此诊断不宣称数值通过。

## 当前实测（固定输入，Layer 0 权重）

| 阶段 | 参考模式 | Shape | Max abs | Max rel | RMSE | Mean abs | NaN / Inf |
|---|---|---|---:|---:|---:|---:|---:|
| Norm 1 | FP64 数学 | 4×1152 | 0.01491529833 | 0.003883726505 | 0.001514395642 | 0.0006219871935 | 0 / 0 |
| Norm 1 | BF16 输出舍入、FP64 累加近似 | 4×1152 | 0 | 0 | 0 | 0 | 0 / 0 |
| QKV，独立链 | FP64 数学 | 4×3456 | 0.03477673391 | 5.293545174 | 0.002848822007 | 0.001762542193 | 0 / 0 |
| QKV，独立链 | BF16 输出舍入、FP64 累加近似 | 4×3456 | 0.000244140625 | 0.01694915254 | 0.00000208051006 | 0.00000001877304856 | 0 / 0 |

各行 zero-reference 数均为 0。QKV 差异未完成逐元素根因定位；当前不能归因于某个特定舍入步骤或判定为生产错误。Norm 的统计均值、方差尚未单独输出。未测试 patch/position、Q/K/V 分离、二维 RoPE、attention、projection/residual、Norm 2、MLP 或完整 Layer 0。

## 构建及重复

在项目根目录执行：

```sh
mkdir -p /tmp/neurx_vision_phase1_1
nvcc -std=c++17 -O2 -lineinfo -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -arch=sm_89 test/native-construction/qwen36_vision_phase1_1_probe.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp src/runtime/model/mapped_weight_store.cpp -lcrypto -lcublas -o /tmp/neurx_vision_phase1_1/probe
/tmp/neurx_vision_phase1_1/probe /app/shuwen/model/Qwen3.6-35B-A3B
```

该 probe 未设置数值验收门槛，退出码仅表示运行及有限值检查完成。两次 sanitizer 运行中观察到相同上述指标；这不足以证明跨环境可重复性。

## Compute Sanitizer

`/usr/bin/compute-sanitizer` 直接启动提示找不到 `libsanitizer-collection.so`；库实际在 `/usr/lib/nvidia-cuda-toolkit/compute-sanitizer/`。`ldd` 对可执行文件和该库均未显示缺失依赖，原始 `LD_LIBRARY_PATH` 为空；仅指向库目录仍无法启动。仓库现有 `docs/reports/QWEN35_P0_SANITIZER_DIAGNOSIS.md` 描述安装包把 launcher helper 放在 `/usr/bin` 而库放在另一目录。使用仓库的 `scripts/run_cuda_sanitizer.py` 合并链接布局及进程级路径，无需修改系统。

独立最小 CUDA 程序直接运行输出 `value=42`；脚本下 memcheck 和 initcheck 均实际运行并报告 `ERROR SUMMARY: 0 errors`。对本次 Norm/QKV probe 运行两个工具，也分别报告零错误：

```sh
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- /tmp/neurx_vision_phase1_1/probe /app/shuwen/model/Qwen3.6-35B-A3B
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- /tmp/neurx_vision_phase1_1/probe /app/shuwen/model/Qwen3.6-35B-A3B
```

该结果只覆盖上述部分 probe 和固定输入；**完整 Layer 0 sanitizer：NOT VERIFIED**。racecheck、synccheck 未运行。

## 性能、显存及未完成事项

CUDA Events kernel 和 stage 时间、Layer 0 总时间及 CUDA Memory API 前/峰值/结束数据：**NOT VERIFIED**。不能以 GPU 系统总使用量冒充本进程峰值。文本推理回归：**NOT VERIFIED**。输入排列和位置、两个数值模式完整 CPU 链、分阶段容差、所有其余阶段和 Layer 0 sanitizer 仍待完成。不得进入连续多层验收。

Phase 1.2 建议先完成从原始 patch 和位置 embedding 开始的双精度与精确 FP32/BF16 语义参考，增加测试专用观测以分离 RoPE、QK、softmax、attention×V 与残差；按每个算子的舍入契约建立阈值并调查 QKV 差异。随后加入 CUDA Events 与显存峰值测量，重跑完整 Layer 0 memcheck/initcheck、重复性和文本回归；所有项目完成前保持 NOT VERIFIED。
