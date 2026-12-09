# 图像预处理与 Patch/Position 验证

状态 **NOT VERIFIED**。当前 NeurX NumPy/Pillow 预处理与独立 NumPy patch 排列参考在五组固定图像上相符；独立参考仍复用了 Pillow bicubic，尚未逐像素验证 checkpoint 指定的 Transformers fast/torchvision resize 后端，因此不能声称官方实现完整等价。没有使用 PyTorch 或 Transformers Runtime 执行模型。

基线 `main` / `2c8934d74bec41aed751599446b92def081d5322`；checkpoint config 的 processor 为 `Qwen2VLImageProcessorFast`、min pixels 65536、max pixels 16777216、RGB mean/std 0.5、patch 16、temporal 2、merge 2。固定语义参考：[Transformers v4.57.1 Qwen2-VL fast processor](https://github.com/huggingface/transformers/blob/v4.57.1/src/transformers/models/qwen2_vl/image_processing_qwen2_vl_fast.py)；本轮 Qwen3.5 模型代码参考固定 commit `2ee140de2a64a4fcfc9a31a1f8d81422c9343ba7`。config 声明 transformers_version 4.57.1，不等同证明该版本 fast 算法数值完全一致。仓库脚本使用 RGB、bicubic、32 对齐、[-1,1]、两帧复制和 merge-block 排列。

独立参考使用显式 2×2 block / patch / channel / temporal 循环；32×32 纯色、64×64 RGB 图案、640×320 横图、由同一真实图片旋转的 320×640 竖图及不同通道颜色在默认 min/max 下均 max abs 0、RMSE 0。横图 `[1,20,40]`，竖图 `[1,40,20]`；该比较不能证明 Pillow resize 与官方 fast backend 的边界/舍入一致。阈值 `2^-22` 用于 FP32 归一化重排测试，范围有限。运行 `python3 scripts/qwen36_vision_preprocessing_acceptance.py`：实际脚本返回 2，因为 fast backend 数值对照未完成；既有三项预处理单测返回 0。日志及机器结果在 `/tmp/neurx_native_multimodal_phase2/preprocess_acceptance.{log,json}`。

真实权重 patch projection 与独立 BF16-stage FP64 点积在固定 2×4 和 4×2 输入的 max/RMSE 均为 0；独立双精度 bilinear 位置嵌入与生产连续链 max abs 均为 0.001953125，relative L2 分别约 0.000101712 和 0.0000929413，均无非有限值。日志 `patch_position.log`。这两组不能代替真实图片所有网格或独立 RoPE 全面验收。

本轮问答 CLI 指定 max pixels 65536；对于 640×320 文字卡实际 resize 为 352×160（grid `[1,10,22]`、220 patches、55 visual tokens），保持近似宽高比；不是上轮将其压成 32×32。checkpoint 默认上限更大，默认条件下该图为 grid `[1,20,40]`、800 patches、200 visual tokens。当前 CUDA encoder 上限为 1024 patches。默认全分辨率完整 Encoder、本次 fast resize 逐像素对照和所有边界仍未验收。
