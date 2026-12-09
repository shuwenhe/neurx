## Phase 2 新增实际图片实验（最新）

受限但保持比例的 352×160 图片对应 grid 10×22、220 patches；独立 CPU 和生产 GPU 各自从相同预处理输入连续运行 27 层及 Merger，最终 [55,2048] relative L2 0.02831313875、cosine 0.9996148985、max abs 0.10546875，非有限值为零。两次生产输出 SHA-256 均为 `504b039a1e8378cdadebb46af6d164506720f065974cb72dc37177e5d6b2985c`。日志 `/tmp/neurx_native_multimodal_phase2/encoder_cpu_compare.log`。

Layer 26 最大差 928 的目标输出在 FC2 前输入已经不同；对两种输入分别使用相同权重隔离时，CPU FP64→BF16 与生产 FC2 各自匹配 4128 和 5056，输入差传播贡献约 932.18。该定位仅覆盖目标元素，不证明整个链数值验收通过；日志 `encoder_real_fc2.log`。未确认新生产 CUDA 缺陷。

真实图像问答及视觉因果性已实际运行，见 [Phase 2/3 报告](QWEN36_MULTIMODAL_PHASE3_IMAGE_QA.md)。正式数值验收仍 NOT VERIFIED；以下保留历史记录。

# Phase 1.3 — Native Vision Encoder 实验

真实生产 `Qwen35VisionEncoder::encode` 已通过现有无 PyTorch 图片预处理分别处理一张合成图片和一张仓库真实图片；每次执行 patch projection、位置嵌入、真实 27 个 Block 和生产 Patch Merger。两次均输出 `[1, 2048]`，NaN/Inf 均为 0。**这是实验性功能运行，预处理和最终特征的独立 CPU/GPU 数值验收仍为 NOT VERIFIED。**

真实 checkpoint config：hidden 1152、depth 27、heads 16、intermediate 4304、patch 16、temporal patch 2、merge 2、output 2048。Merger 的 [Qwen3.5 MoE 官方实现](https://raw.githubusercontent.com/huggingface/transformers/main/src/transformers/models/qwen3_5_moe/modeling_qwen3_5_moe.py) 使用合并前 LayerNorm、4 个 patch 展平、4608→4608 线性、默认精确 GELU、4608→2048 线性；NeurX 现有代码使用对应顺序、各投影和 GELU 后 BF16 RNE。这里是源码与配置审计，不是官方框架计算结果对照。

| 输入 | SHA-256 | grid | patches → merged | 特征 min / max | mean / RMS | host ms |
|---|---|---|---|---|---|---:|
| 合成 32×32 RGB (42,128,218) | `617f433a8f69e44127e3acc7fb530fa4c471dd137d4e530457785ef59d2c0e9b` | 2×2 | 4 → 1 | -0.306640625 / 1.1640625 | 0.00143516575918 / 0.0723017137604 | 1624.29 |
| `artifact/acceptance/qwen35_vision/text_card.jpg` | `05f6d0f407ce1485b7cb5258c54a0e7bbc00c37de62a824b6f615a60b619d434` | 2×2 | 4 → 1 | -0.47265625 / 0.85546875 | 0.00259320152691 / 0.0742447775263 | 1393.60 |

本次特意使用 `min_pixels=max_pixels=1024` 得到小网格：真实原图 640×320 被缩放至 32×32，受最小维度约束改变了宽高比；它不是默认 65536 像素预处理，也不能代表真实图片语义质量。现有预处理进行 RGB、bicubic resize、[-1,1]、时间帧复制和空间 2×2 分组；与官方实现的逐项独立数值对照尚未完成。实测 GPU free 前后值仅作设备空闲观测，不是显存峰值；记录在 `encoder_{real,synthetic}.log`。

`make qwen36-vision-encoder-acceptance` 从源码构建并再次运行两张图片；正常退出的实验被标记 COMPLETED，因缺完整数值证据，Python 与 make 的验收退出状态为 2（make 输出非零）。实际 encoder 的真实图片路径分别执行 memcheck、initcheck，错误数均为 0；它覆盖内部 merger 但不是所有形状的独立 merger 安全验收。非 2×2 网格、最终视觉特征独立 CPU reference、官方预处理精确对齐、峰值显存和数值契约尚未完成。现有视觉 chat 接入源码存在，但本轮没有运行真实图片问答，不能宣称问答正确。
