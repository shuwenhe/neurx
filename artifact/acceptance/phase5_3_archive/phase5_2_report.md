# NeurX Phase 5.2 多模态验收记录

记录时间：2026-12-10（Asia/Shanghai）。总体状态：**BLOCKED**；本报告不把有限样本通过等同于完整验收。

## Git 和原任务

- **PASS**：分支 `main`，HEAD `ab7f6a13f18b71a23ec153cfeea2ca4246640b33`。开始时已有脚本和测试两项未提交修改，本次继续修改它们；未提交。
- **PASS（归档）**：原 PID 75636 自然结束，17 项结果；其退出码未观测。归档 `/tmp/neurx_phase52_archive/qwen36_phase51`，校验清单 `/tmp/neurx_phase52_archive/SHA256SUMS`。原结果 SHA256 `84c996f647a03ef4c246c40d2d962157595748af9a3c20e66d9d83852dab1568`。

## 颜色和 OCR

- **PASS**：六色保存输出 black、blue、green、red、white、yellow 各正确。
- **PASS（保存字符串）**：BLUE 42、HELLO WORLD、123456、NEURX AI、QWEN 3.6 五项均为 5/5 精确匹配，按保存字符串 Levenshtein CER 0。旧运行器调用 `strip()`，原始首尾空白不可恢复，不能报告原始输出精确匹配。
- **PASS（新记录工具）**：完整 stdout 保留；原生 CLI 额外写入一个传输换行，单独去除该换行得到生成文本，并记录 raw/normalized match 和 CER。

## Ground Truth 与照片

- **PASS（素材审计）**：旧 dog 为物种不确定犬科，不纳入精确物种准确率；旧 fruit 为静物画，单独统计。新增 [金毛犬照片](https://commons.wikimedia.org/wiki/File:Golden-retriever-dog-1362597631o6g.jpg)（Karen Arnold，CC0）和 [苹果照片](https://commons.wikimedia.org/wiki/File:Apple_fruit.jpg)（Uptoblue，权利人释放权利）。实际内容、尺寸、SHA256 和来源见 `/tmp/neurx_phase52_assets/manifest.json`。
- **BLOCKED（完整照片理解）**：以下都是相同图片上的三轮连续会话；回答按原始 stdout 保留。汽车、猫和剧院的属性/关系回答不完整；自然场景的主要物体数量没有可靠标注。不能据此给整体准确率。

### photo_apple — photograph

图片：`/tmp/neurx_phase52_assets/apple_fruit.jpg`；退出码 0。

问题：
1. What is the main object and what does it look like? Answer briefly.
2. Describe the scene and where the main object is relative to its surroundings. Answer briefly.
3. How many main objects are visible? Answer briefly.

原始 stdout：

```text
A shiny red apple with water droplets on its skin and a brown stem, set against a dark background.
The main object — a glossy red apple with water droplets — sits centered on a light-colored surface, casting a soft shadow to its right. It’s isolated against a deep black background, making it stand out dramatically. The lighting highlights its curves and texture, emphasizing its freshness and roundness.
One — a single red apple.
```

原始含换行内容和完整 stderr 保存在 `/tmp/neurx_phase52_assets/photo_apple.json`。

### photo_artwork — artwork

图片：`/tmp/qwen36_phase51/photos/fruit.jpg`；退出码 0。

问题：
1. What is the main object and what does it look like? Answer briefly.
2. Describe the scene and where the main object is relative to its surroundings. Answer briefly.
3. How many main objects are visible? Answer briefly.

原始 stdout：

```text
 grapes
The main object is a bunch of grapes, and it is located in the center of the image, surrounded by other fruits and foliage.
1
```

原始含换行内容和完整 stderr 保存在 `/tmp/neurx_phase52_assets/photo_artwork.json`。

### photo_car — photograph

图片：`/tmp/qwen36_phase51/photos/car.jpg`；退出码 0。

问题：
1. What is the main object and what does it look like? Answer briefly.
2. Describe the scene and where the main object is relative to its surroundings. Answer briefly.
3. How many main objects are visible? Answer briefly.

原始 stdout：

```text
 car
 car on road
1
```

原始含换行内容和完整 stderr 保存在 `/tmp/neurx_phase52_assets/photo_car.json`。

### photo_cat — photograph

图片：`/tmp/qwen36_phase51/photos/cat.jpg`；退出码 0。

问题：
1. What is the main object and what does it look like? Answer briefly.
2. Describe the scene and where the main object is relative to its surroundings. Answer briefly.
3. How many main objects are visible? Answer briefly.

原始 stdout：

```text
 cat
The main object is a cat, and it is sitting on the ground.
1
```

原始含换行内容和完整 stderr 保存在 `/tmp/neurx_phase52_assets/photo_cat.json`。

### photo_outdoor — photograph

图片：`/tmp/qwen36_phase51/photos/outdoor.jpg`；退出码 0。

问题：
1. What is the main object and what does it look like? Answer briefly.
2. Describe the scene and where the main object is relative to its surroundings. Answer briefly.
3. How many main objects are visible? Answer briefly.

原始 stdout：

```text
 rock
 desert
2
```

原始含换行内容和完整 stderr 保存在 `/tmp/neurx_phase52_assets/photo_outdoor.json`。

### photo_theater — photograph

图片：`/tmp/qwen36_phase51/photos/interior.jpg`；退出码 0。

问题：
1. What is the main object and what does it look like? Answer briefly.
2. Describe the scene and where the main object is relative to its surroundings. Answer briefly.
3. How many main objects are visible? Answer briefly.

原始 stdout：

```text
 theater
 theater
1
```

原始含换行内容和完整 stderr 保存在 `/tmp/neurx_phase52_assets/photo_theater.json`。

### 新金毛犬照片

三轮问答保存在 `/tmp/neurx_phase52_assets/golden_retriever.stdout` 和 `.stderr`：模型指出金毛犬、草地、一只动物和前景位置。三轮均达到 64 token 上限，不能断言 EOS 正常结束。原 Phase 5.1 六张照片/绘画的回答均达到 32 token 上限。

## 官方参考与数值对齐

- **PASS（CPU 参考环境）**：`/tmp/neurx_phase52_reference`，Torch 2.6.0+cpu、torchvision 0.21.0+cpu、Transformers 5.15.0、safetensors 0.8.0、Pillow 13.0.0、NumPy 2.5.5。官方 `Qwen3_5MoeConfig`、Processor 和全部 333 个视觉权重可加载，27 层与 merger 已导出，全部有限。依赖清单 `/tmp/neurx_phase52_assets/reference_requirements.txt`。
- **PASS（JPEG 解码）**：历史 JPEG SHA256 `05f6d0f407ce1485b7cb5258c54a0e7bbc00c37de62a824b6f615a60b619d434`，640×320 RGB，原生与 PIL 解码最大和平均绝对误差均为 0。
- **FAIL（逐元素相同）/ BLOCKED（容差验收）**：固定 65536 像素限制下，官方与原生 patch 输入形状 `[220,1536]`、grid `[1,10,22]`，最大绝对误差 0.0078431368，平均 1.2537374e-6，相对 L2 9.9889388e-5，cosine 0.9999999950，无非有限值；首个差异 `[51,79]`，resize 为首个已确认差异。尚未证明这是历史 OCR 失败原因。

| 同一官方 patch 输入 | shape | Max abs | Mean abs | Relative L2 | Cosine | NaN/Inf |
|---|---|---:|---:|---:|---:|---:|
| patch_embed | [220, 1152] | 0.001953125 | 8.932701e-09 | 8.431677e-06 | 1 | 0 |
| layer_00 | [220, 1152] | 0.0625 | 0.0007112343 | 0.003258718 | 0.99999469 | 0 |
| layer_01 | [220, 1152] | 0.0625 | 0.001472432 | 0.007012024 | 0.999975416 | 0 |
| layer_02 | [220, 1152] | 0.0625 | 0.001967274 | 0.00833716 | 0.999965247 | 0 |
| layer_03 | [220, 1152] | 0.125 | 0.002325525 | 0.0101836 | 0.999948146 | 0 |
| layer_04 | [220, 1152] | 0.25 | 0.002522882 | 0.0108701 | 0.999940931 | 0 |
| layer_05 | [220, 1152] | 0.25 | 0.002714027 | 0.01254006 | 0.999921396 | 0 |
| layer_06 | [220, 1152] | 0.25 | 0.002834561 | 0.0124807 | 0.999922144 | 0 |
| layer_07 | [220, 1152] | 0.25 | 0.002955179 | 0.0124253 | 0.999922811 | 0 |
| layer_08 | [220, 1152] | 0.25 | 0.003026354 | 0.01300683 | 0.999915415 | 0 |
| layer_09 | [220, 1152] | 3.5 | 0.003287016 | 0.01471248 | 0.999917925 | 0 |
| layer_10 | [220, 1152] | 3.5 | 0.003359734 | 0.01466066 | 0.999918749 | 0 |
| layer_11 | [220, 1152] | 3.5 | 0.003598859 | 0.01456767 | 0.999918385 | 0 |
| layer_12 | [220, 1152] | 3.5 | 0.003991789 | 0.0146479 | 0.999916346 | 0 |
| layer_13 | [220, 1152] | 3.5 | 0.004554367 | 0.01472584 | 0.999912484 | 0 |
| layer_14 | [220, 1152] | 3.5 | 0.005341058 | 0.01406785 | 0.999917128 | 0 |
| layer_15 | [220, 1152] | 3.5 | 0.005994664 | 0.01385839 | 0.999917507 | 0 |
| layer_16 | [220, 1152] | 3.5 | 0.007133505 | 0.01395153 | 0.999912032 | 0 |
| layer_17 | [220, 1152] | 3 | 0.008046577 | 0.01349467 | 0.999915823 | 0 |
| layer_18 | [220, 1152] | 3 | 0.009195059 | 0.01432673 | 0.999903102 | 0 |
| layer_19 | [220, 1152] | 3 | 0.01052014 | 0.01457671 | 0.999897264 | 0 |
| layer_20 | [220, 1152] | 3 | 0.0117576 | 0.01451875 | 0.999896748 | 0 |
| layer_21 | [220, 1152] | 3 | 0.01331973 | 0.01502038 | 0.999888196 | 0 |
| layer_22 | [220, 1152] | 3.5 | 0.01476927 | 0.01369722 | 0.999906412 | 0 |
| layer_23 | [220, 1152] | 4 | 0.01745543 | 0.01706042 | 0.999854503 | 0 |
| layer_24 | [220, 1152] | 4 | 0.01915136 | 0.01702149 | 0.999855178 | 0 |
| layer_25 | [220, 1152] | 4 | 0.02349032 | 0.02284349 | 0.999739246 | 0 |
| layer_26 | [220, 1152] | 1600 | 0.4127337 | 0.02800369 | 0.999608944 | 0 |
| merger | [55, 2048] | 0.08203125 | 0.0007605262 | 0.03088175 | 0.999523109 | 0 |

- **BLOCKED（Encoder / Merger 容差验收）**：未约定合理容差。最后一层最大误差元素官方 4384、原生 5984；将原生倒数第二层输出送入官方最后一层后，最大误差 64、平均 0.0248954、相对 L2 0.00183213。累积误差被放大，但具体算子根因仍未确定。所有张量和指标位于 `/tmp/neurx_phase52_assets/official_trace`、`native_trace` 和 `vision_stage_comparison.json`。
- **PASS（有限 M-RoPE 检查）**：四个单图 grid 的位置 ID 与官方完全一致；真实权重 layer 3 单 token 旋转探针 max abs 0、exit 0。**BLOCKED**：完整 M-RoPE、attention mask、visual token injection、首语言层 inputs_embeds 和 logits 尚未与官方比较。

## 性能

GPU RTX 4060 Ti 16GB，驱动 580.196.07。单图首次请求为新进程，OS 文件缓存状态未知；其后两轮复用同一会话、上下文增长，并非相同条件独立冷启动。显存和 RSS 均为采样峰值。每轮实际生成仅一个 token，decode tokens/s 不适合作为稳定吞吐结论。

| max pixels | resize / patches / visual tokens | preprocess s | vision s | 首次 C++ TTFT s | 后两轮 s | 测试前整卡 MiB | 整卡峰值 MiB | 进程峰值 MiB | CPU RSS KiB |
|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| 65536 | 288×192 / 216 / 54 | 0.228737 | 1.6545 | 70.8494 | 19.5825, 20.0149 | 2123 | 13985 | 11704 | 591152 |
| 131072 | 416×288 / 468 / 117 | 0.326595 | 2.01781 | 109.986 | 20.0065, 18.9516 | 1604 | 13576 | 11704 | 590480 |
| 262144 | 608×416 / 988 / 247 | 0.250514 | 4.25789 | 207.483 | 24.9618, 23.6906 | 1489 | 13325 | 11704 | 577952 |

- **BLOCKED（性能验收）**：每档只有一个新进程的首轮及两个复用会话轮次，不能替代三次相同条件独立测量。高分辨率首次失败并报通用显存准入错误；独立重试成功，原因未定位。原始文件 `perf_65536.json`、`perf_131072.json`、`perf_262144.json`、`perf_262144_retry.json` 位于上述临时目录。

## CUDA Sanitizer

- **PASS（完整红图问答 memcheck）**：Compute Sanitizer 2022.4.1；`python3 scripts/run_cuda_sanitizer.py --tool memcheck -- artifact/build/qwen35_native/qwen35_vision_chat --native-image /app/shuwen/model/Qwen3.6-35B-A3B /tmp/qwen36_phase51/color_red.png 4 65536`；退出 0，输出 red，0 errors，757.03 秒。采样从启动约两分钟后开始，观察到整卡 13390 MiB、目标 11822 MiB，不是全程峰值。
- **BLOCKED（完整红图问答 initcheck）**：同命令将 `memcheck` 换为 `initcheck`；退出 1，365.50 秒，工具摘要 0 errors，但目标报 `mrope GPU memory admission rejected`，未完成问答。基线 1249 MiB，启动后采样整卡 15711 MiB、目标 13644 MiB。不得将 0 errors 视为通过。

## 剩余工作

1. 建立逐层可接受误差阈值并隔离 layer 0 至 layer 26 的第一个重要差异；比较 official inputs_embeds、M-RoPE 旋转、mask 和 logits，复现历史 JPEG 失败。
2. 对关系与外观回答不足的照片增加精确标注和针对性问题；另行统计真实照片与绘画，不将模糊犬科或模糊计数纳入准确率。
3. 每档在受控缓存与 GPU 状态下重复独立进程样本，测量可比较的 TTFT、decode、进程 VRAM 和 RSS。
4. 在可用显存满足完整 initcheck 仪表化需求的环境下重跑；保留当前失败证据。
