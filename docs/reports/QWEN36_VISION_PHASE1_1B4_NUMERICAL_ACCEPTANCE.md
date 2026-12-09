# Qwen3.6 Vision Phase 1.1-B4 数值验收进度

日期：2026-12-09。**Norm 1：NOT VERIFIED；QKV：NOT VERIFIED；Production Kernel Regression：NOT VERIFIED；Attention：NOT STARTED；MLP：NOT STARTED；Full Layer 0：NOT VERIFIED。** 本报告记录部分实测，尚未达到要求的完整验收。

## 基线和环境

开始时 `main` / `2c8934d74bec41aed751599446b92def081d5322`；已有八个未跟踪的 B/B2/B3 文件均保留。RTX 4060 Ti、驱动 580.159.03、NVCC 12.0.140、cuBLAS 120002；新增测试构建于 `/tmp/neurx_vision_phase1_1b4/`。未修改生产 CUDA、S 编译器，不覆盖现有构建产物。

## 输入、权重和参考

新增 `test/native-construction/qwen36_vision_phase1_1b4_norm.cu` 和 `qwen36_vision_phase1_1b4_qkv.cu`，在 B3 测试基础上增加 seed 0–7、全零（8）、交替正负（9）、近零（10）、高动态范围（11）和小幅离散值（12），每项 4×1152。第 12 项**未证明是 Norm 输出 BF16 中点附近输入**，不能作为用户要求的中点针对性覆盖。每项打印原始输入 FP32 存储字节 SHA256；QKV 另打印两份共同投影输入和真实权重、bias 的 SHA256。权重从模型 checkpoint 严格绑定读取，权重与 bias 的 FP32 展开 SHA256 分别为 `c234340e8fb0cf0e323a41d2d76f28ef4083adb97766872f796636bd40917af4` 和 `481d66371fa6702f9cc2bb4529599a5252e6b9106314d47724a6728798ba56ec`；Norm 权重 hash 和原始 BF16 校验详见每个 Norm 日志及 B2 报告。

Norm CPU FP32 与测试专用 CUDA trace 从相同原始输入独立计算，trace 最终输出与生产输出比较；trace 不是生产 kernel 内部插桩。尚未新增完整的 FP64 Norm 数学参考和完整中间阶段分位数、FP32 ULP、中点逐元素分析。QKV 的 mode 0/1 分别让 CPU Norm/GPU Norm BF16 输出作为同一实验内的共同输入，比较 CPU FP64、串行 CPU FP32、独立 cuBLAS FP32 PEDANTIC 和生产投影。程序记录共同输入 hash，但未增加逐元素设备输入回读，故不能以 hash 单独证明实际设备内部输入。

## 实测结果

13 个 Norm 输入与 26 个 QKV 输入/模式组合均执行两次；每组日志逐字一致。所有独立 cuBLAS 结果经 bias 和 BF16 RNE 后与生产投影最终输出逐元素一致。全部 QKV 实验的串行 FP32 与 cuBLAS pre-round 的最大绝对差为 `1.049041748e-5`；各分区按绝对差排序报告 P50/P90/P95/P99/P99.9、最大误差、BF16 ULP 直方图、完全相同比例及位置；FP64 数学对照输出 max abs、max rel、RMSE、mean abs、NaN/Inf。完整结果见 `/tmp/neurx_vision_phase1_1b4/qkv_<输入>_<模式>_1.log`。这些分位数属于 CPU FP32 与 cuBLAS 差，不是所有参考组合的分位数。Norm 的 mean、variance、invstd、normalized、gamma product、affine、BF16 输出的 max abs、max rel、RMSE、mean abs、NaN/Inf 在 `/tmp/neurx_vision_phase1_1b4/norm_<输入>_1.log`；日志中的 trace 最终 BF16 与生产输出差异数均为 0。未输出全部 BF16 不一致点的中点分析，也尚无 FP32 ULP 直方图。

B3 的 BF16 RNE 测试在本目录重新构建并重复两次，16 个案例 CPU/GPU 一致；该测试缺少独立手写预期值及更完整 NaN/Inf 边界，不构成完整舍入验收。

## 数学界与契约状态

每个 QKV 输出在 CPU 上计算 `A = sum(abs(x_i*w_i))`，使用 `u=2^-24` 和 `gamma_1152=1152*u/(1-1152*u)`，将 `gamma_1152*A + u*(abs(fp64_dot)+abs(bias))` 作为串行 FP32 的理论参考界；26 组中未观察到 CPU FP32 对 FP64 结果超过该界。日志每个分区报告最大界和超过界数量，未保存每个输出的 A、界及中点距离。这个界依赖标准舍入模型和无异常下溢/溢出等假设，bias 项仅为当前分析近似；独立乘加、FMA 和并行规约的精确界及适用假设仍需严格区分，不能把它作为 cuBLAS 的已证硬界。BF16 最终舍入接近中点时可跨相邻结果，不能单独用全局 ULP 阈值验收。没有按当前最大实测误差设容差；Norm FP32/BF16、QKV FP32/bias/BF16 和中点敏感性的完整有依据标准仍未建立。

## Sanitizer 与重复性

通过仓库脚本对 Norm seed 1、QKV seed 1 mode 0 和 BF16 RNE 分别运行 memcheck、initcheck 各两次，12 次均有 `ERROR SUMMARY: 0 errors`，日志在 `/tmp/neurx_vision_phase1_1b4/*check*.log`。其余输入没有逐项执行 Sanitizer；不能将这 12 次视为全矩阵安全验收。生产 kernel 的完整回归和文本推理回归未运行。

## 未完成与下一步

仍须补全定向中点输入、独立 FP64 Norm、FP32 ULP、每阶段全量分位数、BF16 差异逐点中点分析、每通道误差界及数据保存、输入设备回读、FMA/并行规约与 bias 的严谨误差模型、全部验收案例的 sanitizer 和回归。必须在这些证据充分之后才可分别判断 Norm 与 QKV。当前不建议基于本报告宣布数值验收完成。

## 复现

```sh
nvcc -std=c++17 -O2 -lineinfo -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -Xcompiler=-ffp-contract=off -arch=sm_89 test/native-construction/qwen36_vision_phase1_1b4_qkv.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp src/runtime/model/mapped_weight_store.cpp -lcrypto -lcublas -o /tmp/neurx_vision_phase1_1b4/qkv
/tmp/neurx_vision_phase1_1b4/qkv /app/shuwen/model/Qwen3.6-35B-A3B 1 0
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- /tmp/neurx_vision_phase1_1b4/qkv /app/shuwen/model/Qwen3.6-35B-A3B 1 0
```

Norm 以相同 flags 和依赖编译 `qwen36_vision_phase1_1b4_norm.cu`；所有编译与运行日志保留在上述临时目录。构建继承旧 probe 中重命名 main 的警告，相关函数未调用，但需要后续清理。

## B4 补充运行：逐输出明细及完整现有矩阵 Sanitizer

重新检查时仍为 `main` / `2c8934d74bec41aed751599446b92def081d5322`，保留全部已有未跟踪文件。新增 `test/native-construction/qwen36_vision_phase1_1b4_norm_details.cu` 和 `qwen36_vision_phase1_1b4_qkv_details.cu`；二者构建于 `/tmp/neurx_vision_phase1_1b4/`。

对先前 13 个输入的 Norm 和 26 个 QKV 输入/模式组合，使用 `scripts/run_cuda_sanitizer.py` 分别执行 memcheck、initcheck 各两次，**156/156 份日志**包含 `ERROR SUMMARY: 0 errors`。这是旧 Norm/QKV probe 的完整既有矩阵，不包含新增 details probe 的全矩阵；后者只对 seed 1、QKV mode 0 分别执行 memcheck、initcheck 各两次，8 份日志均为零错误。BF16 RNE 的两次 memcheck/initcheck 结果见上一节。

新增 Norm details 对每个阶段报告 CPU FP64 数学参考与 GPU trace 的 max abs/max rel/RMSE/mean abs/NaN/Inf，CPU FP32 与 GPU trace 的绝对误差 P50/P90/P95/P99/P99.9 和 FP32 ULP 直方图，并打印所有 BF16 不一致元素的 affine、中点及距离。13 个输入各执行两次，逐字一致；在这个输入集中，仅 seed 1 和 2 各出现一个 BF16 差异，与 B3 对中点的追踪一致。特别注意程序的 `midpoint_if_adjacent` 只有在两个结果为相邻 BF16 时才是它们的实际舍入中点；不得将其推广到相距多 ULP 的情况。seed 1/2 是已经实测 affine 落在 BF16 中点附近的可复现输入，可作为已发现的中点敏感样本；第 12 项本身仍未被证明是独立构造的中点输入。GPU 中间数据由测试 trace kernel 获取，生产 kernel 只对比最终输出。

新增 QKV details 对每个输出记录 FP64 数学参考、串行 CPU FP32、cuBLAS FP32、`A_j`、理论参考界、BF16 中点距离、生产 BF16，并按 Q/K/V 输出 CPU FP32 对 cuBLAS 的 FP32 ULP 直方图。26 个输入/模式各执行两次、日志逐字一致，共 26×13824 条输出记录，见 `/tmp/neurx_vision_phase1_1b4/details_<seed>_<mode>_1.log`。其余对照指标见每份日志的分区摘要。理论界是程序中具体的串行模型参考，尚未证明适用于 cuBLAS 规约；中点计算以 FP64 值最近 BF16 和其朝 FP64 值方向的相邻 BF16 构造，极端无穷/NaN 情况不在本测试的有效域内。

新增 details 测试未对所有输入逐一运行 Sanitizer；旧测试和新增测试在浮点主路径上相近，但这不能替代对新可执行文件的全矩阵插桩。Norm BF16 完整量化误差契约、QKV bias 舍入与 FMA/并行规约的严格界、GPU 生产路径实际输入的逐位回读及具独立预期值的 RNE 边界测试仍未完成。Norm 全部阶段的 BF16 差异数量/中点分析与 FP64、FP32 每种组合的分位数也未完全覆盖。生产文本推理回归尚未执行。**Norm 1、QKV 和 Production Kernel Regression 均继续 NOT VERIFIED。**
