# Phase 4 原生多模态运行时

当前 Git `main` / `44b2b55066647a411d76741b9ad4261e5715ac93`，附件基线 `2c8934d7` 为祖先。构建与实验位于 `/tmp/neurx_native_multimodal_phase4`；二进制 SHA-256 `00a1403c573fd5e9f6e0e9b901374427ba6df75dce15c7ea7de08c410613585f`。保留工作区和既有构建产物，没有提交。

新增 C++ JPEG/PNG 图像解码、读取 checkpoint 预处理配置、保持比例的 32 对齐 smart resize、抗混叠 cubic resize、归一化、时间维复制和 merge-block patch 排列。现有原生 tokenizer、Vision Encoder、Merger、LLM session 和解码被复用。PNG 的 alpha 直接丢弃；未应用 JPEG EXIF orientation，ICC/色彩管理未独立验收。

实际生产入口示例（图片直接传递至 C++，不生成 patch 临时文件）：

```bash
printf 'What is the dominant color in this image? Answer with one word.\n' | env PATH=/nonexistent /tmp/neurx_native_multimodal_phase4/qwen35_vision_chat --native-image /app/shuwen/model/Qwen3.6-35B-A3B /tmp/neurx_native_multimodal_phase2/red.png 4 65536
```

生产进程在 `PATH=/nonexistent` 环境实际运行；测试驱动器使用 Python 进行启动和资源采样。`ldd`/`readelf` 显示 libpng、libjpeg、CUDA/ICU 等依赖且未显示 Python；完整 QA 的 `strace execve` / 文件访问审计尚未完成，不能据此声称完整隔离验收 PASS。

| 样例 | 输出 | 退出 | 网格和计时 |
|---|---|---:|---|
| red | red | 0 | native_resize=256x256 grid=16x16 max_pixels=65536 |
| blue | blue | 0 | native_resize=256x256 grid=16x16 max_pixels=65536 |
| ocr | blue42 | 0 | native_resize=352x160 grid=10x22 max_pixels=65536 |
| scene | The main objects in this image are:  1. **Two weathered wooden posts** — These | 0 | native_resize=320x192 grid=12x20 max_pixels=65536 |
| default_ocr | DRT | 0 | native_resize=640x320 grid=20x40 max_pixels=16777216 |

文字卡真实内容为 `BLUE 42`，原样严格匹配失败；忽略大小写和空格后匹配。照片回答的材质未被证实，20 token 限制造成截断。所有命令、图片哈希、输出、采样显存和逐例原始 stderr 在同名 JSON 和 `native_qa.log`。

固定红/绿/蓝及原尺寸形状样例与先前 Pillow 输出逐元素一致；非对称 pattern、灰度、alpha 与 JPEG resize 存在差异：文字卡受限 resize 的 max abs 0.0862745、RMSE 0.00151197；原尺寸默认文字卡 JPEG 的解码和 patch 比较 max abs 0。官方 fast 后端及有/无缩放的完整图像矩阵未完成，所以官方预处理一致性 **NOT VERIFIED**。诊断 `make qwen36-native-preprocessing-diagnostics` 按证据不足返回脚本 2、GNU make 2。

1024 patch（512×512）边界已通过 CPU 原生预处理，1088 patch（544×512）被明确拒绝；该检查不证明 1024 patch 完整 GPU Encoder 可运行。完整 Encoder/merger 数值契约、文本历史回归、MRoPE、chunk/state、场景语义和生产就绪仍 NOT VERIFIED。

Full QA Sanitizer 状态见 JSON 和 `full_*_progress.log`；只有退出 0 且 ERROR SUMMARY 为 0 才可通过。旧版本组件结果见 Phase 3 报告，不能冒充当前二进制完整安全验收。

性能详见 [性能报告](QWEN36_PHASE4_PERFORMANCE.md)；MRoPE 详见 [专项报告](QWEN36_MROPE_ACCEPTANCE.md)。本轮未进行 MoE 关键路径优化，也未做 A/B 基准。

默认配置真实文字卡使用 `[1,20,40]`、800 patches 和 200 视觉 token，完整 27 层及多模态 prefill/decode 进程退出 0，原始回答是 **`DRT`**，与文字 `BLUE 42` 不符；不是语义成功。未 resize 的原生 JPEG patch tensor 与既有 Pillow 路径逐元素一致，因此该样本的上述分辨率结果差异不能简单归咎于 JPEG 解码差异；根因尚未确定，也不能排除模型精度、视觉序列长度或位置等因素。该问题需要针对 55 与 200 视觉 token 构造可复现的逐阶段/位置对照，不应通过缩小图片掩盖。

CPU 独立 AddressSanitizer/UBSan 红色 PNG 测试和 JPEG 图案诊断各退出 0，日志分别为 `native_preprocess_asan.log` 与 `jpeg_asan.log`；这不替代完整 CUDA 检查。

## Phase 4.1 补充结论（2026-12-09）

固定文字卡在 `352x160` 下重复两次输出 `blue42`；在真实默认 `640x320` 下重复两次输出 `DRT`。完整多模态 memcheck 实际退出 0 且 `ERROR SUMMARY: 0 errors`；完整 initcheck 实际退出 1，应用因 `mrope GPU memory admission rejected` 提前失败，不能标记 PASS。

Native 与 Pillow 在 `640x320` 的 patch tensor逐元素一致（max abs 0，mismatch 0）。200 个视觉 token 与全部 409600 个 Merger embedding 的生产注入 mismatch 均为 0。固定 Merger replay 与原始图片的 248320 logits byte-identical，chunk 16/32/64/128/221 的日志 SHA-256 完全一致，因此当前证据排除了 patch tensor、visual injection、chunk boundary 和固定 Merger replay 的直接差异。

800-patch Encoder 已跑完 27 层，Merger 为 `[200,2048]`，409600 元素无 NaN/Inf。55-token 固定 Merger replay 输出 `blue42`，200-token 固定 replay 输出 `DRT`。目前证据不足以确认视觉特征、200-position MRoPE 或 checkpoint OCR 能力中的具体根因，未修改生产代码，也不得宣称生产就绪。
