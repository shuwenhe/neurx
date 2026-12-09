# Qwen3.6 Vision Transformer Phase 1 — 审计与初步验证

日期：2026-12-09。状态：**进行中，未完成验收**。

## 仓库和模型

- 分支 `main`，HEAD `1071de1ccd81a80d74e1596fb0f0f1d7e3c76712`。审计开始时 `git status --porcelain=v1 --untracked-files=all` 无输出。
- 模型目录 `/app/shuwen/model/Qwen3.6-35B-A3B`。尽管目录名为 Qwen3.6，`config.json` 的 `model_type` 和架构分别为 `qwen3_5_moe` 和 `Qwen3_5MoeForConditionalGeneration`。
- 视觉配置：depth 27，hidden 1152，heads 16，head dimension 72，intermediate 4304，`gelu_pytorch_tanh`；输入通道 3，空间 patch 16，时间 patch 2，spatial merge 2，位置表 2304×1152，输出维度 2048，deepstack 为空。
- 实际 safetensors header：Layer 0 QKV weight/bias `[3456,1152]` / `[3456]`，output projection `[1152,1152]` / `[1152]`，MLP FC1 `[4304,1152]` / `[4304]`，FC2 `[1152,4304]` / `[1152]`；两个 norm 的权重和偏置均 `[1152]`。以上均 BF16，线性层权重按 `[out,in]` 存储。patch 权重 BF16 `[1152,3,2,16,16]`，bias `[1152]`。

## 架构与现有代码

[Transformers 的 Qwen3.5 MoE 实现](https://github.com/huggingface/transformers/blob/main/src/transformers/models/qwen3_5_moe/modeling_qwen3_5_moe.py)给出 LayerNorm（epsilon 1e-6）、QKV、二维空间 RoPE、非因果 attention、输出投影和残差，然后 LayerNorm、FC1、GELU、FC2 和残差。视觉塔的二维 RoPE 不应与文本侧三轴 MRoPE 混同。位置 embedding 在 block 前加入；patch 是带 bias 的 Conv3d。官方默认 attention 后端可能与当前显式 eager 风格 BF16 舍入不同，必须分别定义比较契约。

仓库已有 `src/runtime/model/qwen35_vision_binding.cpp` 的严格配置、shape、dtype 和未知张量检查；已有 `backend/platform/cuda/qwen35_vision_patch.cu`、`qwen35_vision_norm.cu`、`qwen35_vision_attention.cu`、`qwen35_vision_mlp.cu`、`qwen35_vision_block.cu`、`qwen35_vision_encoder.cu`。视觉 attention 当前仅支持单图、空间 grid 且最多 1024 patches，encoder 在 27 个 block 后调用 merger。现有 block 使用真实 BF16 权重，FP32 存储/计算及显式 BF16 舍入，尚不能称为完整 BF16 验收。

## 运行记录

- GPU：NVIDIA GeForce RTX 4060 Ti 16 GB；驱动 580.159.03。初始 `nvidia-smi` 显示 1410 MiB 已用，含桌面及其他进程；不是本测试峰值显存。
- 系统 NVCC 12.0。首次缺少项目的 `-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0` 参数，编译失败于系统头文件的 `__builtin_dynamic_object_size`。使用 makefile 的对应参数、`--fmad=false -arch=sm_89` 后，将现有 block 测试构建到 `/tmp/neurx_vision_phase1_block`，没有覆盖现有构建产物。
- 使用真实模型和 2×2 patch 输入运行 `test/native-construction/qwen35_vision_block_checkpoint_test.cu`：Layer 0 最大绝对误差 0.0078125，RMSE 0.000278889。全程输出 27 行，最大逐层同输入误差 0.03125。该测试的 CPU 参考采用双精度运算及 BF16 舍入，但每一层都从 CUDA 前一层结果开始，因此不是独立 CPU 27 层链，不能当作最终特征数值验收；输入也未覆盖完整图像预处理和位置 embedding。
- 该测试使用逐元素 `0.15 + 0.05*abs(reference)` 的宽阈值，且未报告最大相对误差、NaN/Inf 计数、分阶段误差、峰值显存或 kernel 时间。已有数字只作为初步排查结果，不表示 Phase 1 已通过。
- `compute-sanitizer --tool memcheck` 未启动：`Unable to find injection library libsanitizer-collection.so`。文件存在于 `/usr/lib/nvidia-cuda-toolkit/compute-sanitizer/`；设置 `LD_LIBRARY_PATH` 后错误仍然存在。没有得到 sanitizer 结果。

## 本次修改与未完成事项

本次只新增本报告；没有修改生产代码、文本推理或编译器仓库。现有 CUDA 产物未覆盖。尚未建立符合要求的独立逐阶段 CPU reference 和自动化数值指标，尚未验证连续两层、四层及独立 27 层参考链或最终视觉特征，也未采集峰值显存、kernel 时间和有效 sanitizer 结果。不能宣称 Layer 0 验收或 27 层完成。

下一步：先构建逐阶段可观测的 Layer 0 测试，明确 CPU 参考和 BF16 舍入、attention 后端、相对误差零值处理及容差；用真实权重逐项检查 LayerNorm、QKV、RoPE、attention、MLP、残差、完整 block，并检查非有限值。之后修复 sanitizer 环境并重复，再按 2、4、27 层建立独立参考链，验证包含位置 embedding 和 merger 的最终特征，记录时间及峰值显存。
