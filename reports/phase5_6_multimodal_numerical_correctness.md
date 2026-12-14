# Phase 5.6: Qwen3.6 Native Multimodal Numerical Correctness

**状态：NOT VERIFIED（进行中）**。本报告的 PASS 仅适用于明确限定的样本和范围；没有固定正式浮点验收容差，不能由 top-1 一致推出数值验收通过。

## 环境与基线

- 初始 HEAD `77936b3e3944dc9edab106030e17b1de4d281af6`，工作树初始干净；模型 `/app/shuwen/model/Qwen3.6-35B-A3B`。
- RTX 4060 Ti 16 GiB；NVIDIA driver 580.196.07（报告 CUDA 13.0），实际 nvcc 12.0.140。官方参考 CPU torch 2.13.0+cpu、Transformers 5.3.0、accelerate 1.14.0；模型权重为本地真实 BF16 checkpoint，CPU 加磁盘按需卸载。详细配置、模型索引和图片哈希见 [environment.json](../artifact/acceptance/phase5_6/environment.json)。
- 历史 Phase 5.2/5.4/5.5 报告已读取；未修改模型或 `/app/shuwen/s`，未执行 Git 历史修改或推送。历史二进制张量和临时 Python 环境缺失，本次另行采集，不将历史结果当成本次通过。

## 本次样本与捕获

真实 `artifact/acceptance/qwen35_vision/text_card.jpg`，英文 OCR 问题，max pixels 65536，352×160，grid `[1,10,22]`，55 个视觉 token，79 个输入 token，输出预算 4。输入图片、提示、版本及权重必须一致才能比较。

- **PASS（限定）**：`NEURX_QWEN35_CAPTURE_DIR` 默认关闭，目录必须预先存在，拒绝覆盖已有捕获。仅原生 C++/CUDA 路径采集；最终测试见 `final_unit_tests.txt`、`position_test_final.txt`；最终编译记录 `build_image_observer.txt`。
- **PASS（限定）**：同一样本诊断开关生成的 stdout 字节一致，旧/新诊断运行的完整首 token logits 逐元素一致。最终位置修复后的开启/关闭 stdout 也字节一致，两次开启捕获的首 token logits 逐元素一致；诊断关闭的 logits 未独立捕获，不能据此宣称全域等价。
- **PASS（限定）**：122 个张量，包括原图尺寸、resize RGB、normalized patch、grid、patch embedding、位置叠加结果、27 层视觉输出、merger、token IDs、image mask、位置索引、delta、分块 inputs_embeds、40 层语言输出、最终 RMSNorm 和首 token logits；统计、shape、dtype 和 SHA-256 见 `tensor_manifest_final_capture.json`。所有采集张量无 NaN/Inf。两个分块的 80 个语言层张量可按 token 顺序拼接。
- **NOT VERIFIED**：单独的 vision position embedding/RoPE、完整 attention mask 语义、MoE 路由与权重、KV cache 和 decode 全路径尚未由本机制完整捕获；多图诊断和其他输入路径尚未覆盖。捕获仅在 `--native-image` 单图首轮覆盖视觉数据，不将该范围扩大到其他入口。
- `artifact/acceptance/phase5_6/` 下 `.f32`、`.i32`、`.npy` 及其他大数据是本机证据；检查 Git ignore 状态和备份需求，不能假设普通提交一定包含全部二进制。

## 数值与交叉对照

- **PASS（限定）**：采用同一原生视觉向量时，真实 checkpoint 文本 embedding 与生产融合输入 79×2048 逐元素一致；更换为官方视觉向量则不同，见 `final_inputs_embeddings_comparison.json`。
- **PASS（限定）**：官方 tokenizer/template 与原生 79 个 input IDs 完全一致；官方 `get_rope_index` 与本样本的 3×79 position IDs 和 delta `-44` 全等；见 `template_comparison.json`、`position_comparison.json`。
- **PASS（参考重复性，限定）**：官方同一 CPU 后端重复计算的首 token logits 逐元素一致；视觉首层、末层和 merger 抽查逐元素一致。没有据此制定跨后端容差。
- **NOT VERIFIED（数值验收）**：官方及原生使用相同的原生预处理像素，与完整模型一致的 float32 默认 dtype 参考下，27 层与 merger 的误差在 `vision_comparison_float_default.csv`；修复前末视觉层 relative L2 0.01937、merger 0.02520；修复后分别为 0.02012、0.02672（`vision_layer_comparison_final_capture.csv`）。单点位置修正不保证后续误差单调下降。此前 `vision_layer_comparison.csv` 的独立脚本将默认 dtype 设为 BF16，会改变位置插值坐标，不作为完整模型基线。官方慢速图片处理器在该样本的 normalized pixels 与原生逐元素一致（`official_preprocess_comparison.json`）；官方 fast 处理器与正式容差尚未验证。参考版本和历史报告不同。
- **PASS（位置插值定点修复，有限范围）**：原实现先用 FP32 合成位置向量再舍入，而官方 BF16 路径先舍入插值权重、乘积及各次加法。已修复 `qwen35_vision_position.cpp`；真实权重下 10×22、16×16、20×40 的确定性输入逐元素对照均通过，修复前三种网格分别不一致 11831、14055、42050 个元素。原始失败及通过日志为 `position_test_before.txt` 和 `position_test_after.txt`；单样本真实 patch 输入修复后与官方位置叠加完全一致。
- **NOT VERIFIED（首层 attention 根因）**：相同官方首层输入，完整首层 relative L2 0.0033015。`layer0_operator_comparison.csv` 中 norm1 relative L2 0.0000222、QKV 0.0000517、attention 输出投影 0.002260。投影以后的差异包含前序传播，相同原生 RoPE 输入时，原生 attention AV 与官方 CPU BF16 SDPA relative L2 0.003159（`attention_same_input.json`）；RoPE 输出差异 0.0000585，AV 输出差异 0.003159（`attention_operator_comparison.json`）。相同 QKV 的 CPU 舍入消融（`attention_rounding_ablation.json`）表明，复现 score 和概率的 BF16 舍入可接近原生 AV（relative L2 0.0000248）；去除 score 舍入的 FP32 中间路径与官方 SDPA 更接近（0.001026 对 0.003159）。在与完整模型一致的 float32 默认 dtype 参考下，隔离候选使 27/28 项误差降低，merger relative L2 从 0.02520 降至 0.01852（`vision_comparison_float_default.csv`）。当前仍为单样本，最终语言输出与生产容差未验证，故未切入生产。该段首层算子隔离基于 BF16 默认 dtype 的独立参考，需要按 float32 默认 dtype 重跑。
- **NOT VERIFIED（语言与最终 logits）**：`language_layer_comparison_final.csv` 为官方整段 BF16 与修复后原生分块、量化专家路径的 40 层比较，融合视觉向量也不同，不能将差异全部归因某一语言层。真实完整首 token logits 修复前 relative L2 0.22568、top-1 一致；修复后 relative L2 0.33885、cosine 0.94279、KL(official||native) 1.92367、top-1 不一致、top-5 重合 4/5、top-10 重合 8/10，双方无非有限值。两者分别为 ` BLUE` 和 `BLUE`，文本输出仍为 `BLUE 42`。完整指标见 `position_fix_logits_comparison.json`。此结果不支持宣称端到端数值改善。
- **PASS（四组实验已执行，非数值验收）**：官方视觉+官方语言 A、原生视觉+官方语言 B、官方视觉+原生语言 C、原生视觉+原生语言 D；修复后见 `final_cross_four_way.json`。A/B 相对 L2 0.36227，A/C 0.24813，B/D 0.18009，C/D 0.19456。原生探针 D 与生产首 token logits 逐元素一致；B 与 D top-1 均为 `BLUE`，A 与 C 均为 ` BLUE`。差异不能简单归因于某个组件，官方 BF16 与原生量化专家精度不相同。

## 语义与 CUDA 安全

- **PASS（单样本有限范围）**：原生文字卡输出 ` BLUE 42`；4 token 达预算，不声称 EOS 或完整 OCR 验收。官方无缓存完整前缀重算也输出 ` BLUE 42`（IDs 54018、220、19、17）；官方 Transformers 5.3.0 `generate` 缓存路径输出 ` BLUEibuinhaanye`（IDs 54018、55076、41812、46673），见 `official_generation/`、`official_recompute/`。显式 position_ids 的 `official_manual_cache/` 在第二步也与同前缀无缓存重算分歧（relative L2 0.99210）；二者首步 logits 完全一致。该实验尚未排除缓存调用或参考版本配置问题，不能将差异直接归因于 NeurX。
- **PASS（旧诊断二进制、单样本）**：完整文字卡 `initcheck` 退出 0、0 errors，4 token 生成；见 `initcheck/`。此二进制早于语言层捕获扩展，最终二进制需重新验证。
- **PASS（六色单样本集）**：六张纯色图在 65536 像素上原生输出标准化后均与标签一致；官方参考六项首 token 也均对应标签。具体原始输出、生成 token、TTFT 和采样进程显存见 `qa/native_colors.json`、`qa/official_colors.json`；官方只计算了首 token。
- **PASS（修复前的有限图卡）**：`HELLO WORLD`、`123456`、`你好世界` 原样识别，CER 0；红方块和右侧蓝圆关系回答正确，官方各 OCR 只取首 token；见 `qa/native_ocr.json` 和 `qa/official_ocr_first_tokens.json`。红图五轮得到 red、red、red、red、红色（`qa/native_extended.json`）。这些是位置修复前结果。
- **FAIL（默认/高分辨率文字卡，修复前后）**：默认和 262144 都是 20×40、800 patch；修复前输出 `DRT`，修复后默认输出 `DREAM`，均非 `BLUE 42`。官方同配置无缓存重算得到 `DRT` 后遇 EOS，说明官方在该图片也识别失败；原生输出 `DREAM` 仍与官方不同。`official_high/result.json` 含 EOS 后额外重算的一个 token，不应当作正常生成的一部分。
- **NOT VERIFIED**：照片、多图切换、纯文本回归及修复后语义全量回归尚未完成；不得用历史成绩替代。
- **PASS（位置修复前二进制、单样本）**：完整文字卡 memcheck 退出 0、0 errors，覆盖视觉编码、prefill 和 4 token 生成；见 `memcheck/`。
- **PASS（修复后二进制、单样本）**：完整文字卡 memcheck 退出 0、0 errors，含视觉编码、prefill 与四 token 生成，见 `final_memcheck/`。
- **NOT VERIFIED**：修复后二进制 initcheck 正在运行；racecheck/synccheck，以及其他输入、默认分辨率和显存条件下的全链安全。

- **PASS（有限缓存对照）**：单个真实文字卡、固定三个 decode token 下，默认 28-slot 与 8-slot 的 prefill 和三步 decode logits 逐元素一致；两种配置 reset 后首 token logits 均与各自首次一致。只覆盖单输入和少量步骤，未审计每层 router、专家哈希与执行次数。40 条缓存统计已采集，但不含层号：28-slot 命中 876、未命中 1364、替换 277；8-slot 命中 333、未命中 1907、替换 1587，见 `final_cache_run/cache_stats_summary.json`。修复后见 `final_cache_run/comparison.json`。在强制相同官方 token 前缀下，首 token top-1 不同，后续三步 top-1 一致；完整误差见 `final_decode_comparison.json`。

## 修改文件

- `backend/platform/cuda/qwen35_vision_position.cpp`：按官方 BF16 顺序进行插值舍入；这是数值计算修复。
- `backend/platform/cuda/qwen35_diagnostic_capture.h`、`qwen35_vision_chat.cpp`、`qwen35_vision_encoder.cu`、`qwen35_model_session.cu`：默认关闭的生产路径张量捕获；不启用 trace 时沿用原计算路径。
- `src/runtime/model/qwen35_native_image.h` 和 `.cpp`：可选图像观察回调，以获得原图尺寸与实际 resize RGB。
- `test/native-construction/test_phase56_capture.py`、`test_phase56_image_observer.py`、`test_phase56_position_official.py`、`qwen35_position_reference_probe.cpp`：捕获、图像观察与真实权重位置对照测试。
- `artifact/acceptance/phase5_6/`：参考、隔离探针、比对脚本和本次证据；`reports/phase5_6_multimodal_numerical_correctness.md`：本报告。

工作期间 `.gitignore` 出现外部修改，本次未修改或还原该文件。

## 编译、复现与风险

```bash
cd /app/shuwen/neurx
make artifact/build/qwen35_native/qwen35_vision_chat
mkdir -p /tmp/neurx56-capture
printf 'Read the text exactly as shown in the image.\n' | \
  NEURX_QWEN35_CAPTURE_DIR=/tmp/neurx56-capture \
  artifact/build/qwen35_native/qwen35_vision_chat --native-image \
  /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/text_card.jpg 4 65536
python3 -m unittest discover -s test/native-construction -p test_phase56_capture.py
python3 -m unittest discover -s test/native-construction -p test_qwen35_image_preprocess.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6/official_full_offload.py
```

其余运行和对照脚本、日志及数据均在 `artifact/acceptance/phase5_6/`。固定的路径和运行先后关系见各脚本；为避免覆盖证据，应先使用新的输出目录。完整模型官方参考使用 CPU 和磁盘卸载，耗时和可用性受机器内存、存储与库版本影响。`official_full_offload.py` 使用已采集的原生 pixels；因此它不是独立预处理验证。

## 未完成及后续

- 固定有依据的跨精度和后端容差；区分 BF16、Q4 路由专家及 prefill chunk 的影响。
- 完成 RoPE、attention score、softmax、AV 和投影的同输入逐算子对照；定位可复现的根因后才修复并做修复前后验证。
- 记录 router、专家选择/权重/执行次数/缓存命中和 KV 位置；验证 8-slot 与默认配置及 prefill/decode。
- 完成全部真实语义样本、默认和 800-patch 路径、最终二进制 sanitizer；将未运行项保留为 NOT VERIFIED。

### Phase 5.6.1 后续勘误（保留历史原文）

最终二进制的完整 `initcheck` 已结束，退出 0、报告 0 errors；与 `final_code_sha256.txt` 中记录的二进制及源文件哈希一致，证据在 `final_initcheck/`。历史文字和部分实验 JSON 中关于当前原生专家使用 Q4 的描述未获代码支持：当前 `read_qwen35_expert` 验证并原样复制 BF16 权重位模式，`upload_expert` 直接上传这些 BF16 位模式；新结果及边界详见 `phase5_6_1_native_vision_precision.md`。历史数值数据保持不变。
