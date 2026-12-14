# Phase 5.6.1：原生视觉数值精度与端到端对齐

本报告记录实际执行的数据及边界；未运行项目不得据此视为通过。证据目录 `artifact/acceptance/phase5_6_1/`，历史原始证据保存在 `artifact/acceptance/phase5_6/`。

## 环境和版本

- Git HEAD `0f9535d269c8c1ede36eeab18b6841c940772aa9`；模型 `/app/shuwen/model/Qwen3.6-35B-A3B`，真实权重，官方参考 Transformers 5.3.0 / PyTorch 2.13.0 CPU、BF16 权重和磁盘卸载。
- GPU RTX 4060 Ti 16 GiB，NVIDIA 驱动 580.196.07，驱动报告 CUDA 13.0；实际 nvcc 12.0.140。原生二进制 SHA256 `53a93fafc10ab117fc1051ccaacc49257ff4410ee1885277c826cecbe0dab133`，与历史最终 sanitizer 二进制相同。
- **PASS（相同二进制、单张真实图片及四 token）**：完整生产路径 memcheck、initcheck 均退出 0、报告 0 errors；原始记录分别位于 `phase5_6/final_memcheck/`、`phase5_6/final_initcheck/` 与 `phase5_6/final_sanitizers_progress.txt`。不代表其他样本和配置已检查。

## 已测量结果

- **PASS（位置算子，3 个网格）**：位置插值与官方 BF16 权重及操作顺序逐元素一致。它只修复一个算子，不能保证带其它误差的整个非线性网络距离官方输出更近。文字卡上视觉 merger 相对 L2 从 0.02520 到 0.02672，完整首 token logits 从 0.22568 到 0.33885；首 token 从与官方一致变为官方 ID 54018（` BLUE`）与原生 ID 62158（`BLUE`）。**根因的精确误差抵消机制 NOT VERIFIED**，不能从相关性证明。
- **PASS（第 0 层有限采样，非正式验收）**：相同官方输入、真实权重，第一个可见分歧在 norm1，相对 L2 `1.1924e-5`；QKV `4.4198e-5`；RoPE 输出 `4.8555e-5`；attention × V `0.00317448`。第一个显著跃升在 attention 区间，但输入到各后续算子也已分歧，不能将差值全部归因于单个算子。`vision_operator_error_matrix.csv` 含 8 个实际捕获的节点；其余细分算子和官方 FP32 尚未测量，**NOT VERIFIED**。
- **PASS（同 QKV 输入的离线注意力消融，单样本）**：对 CPU SDPA，原生 attention 输出相对 L2 `0.0031593`；CPU 复现 BF16 score+probability 为 `0.0031594`、仅 score BF16 为 `0.0029994`、仅 probability BF16 为 `0.0015323`，两者使用 FP32 中间量为 `0.0010265`。这支持 score 舍入是该样本显著误差来源，不等于证明全部端到端误差的唯一根因。证据 `phase5_6/attention_rounding_ablation.json`。
- **NOT VERIFIED（完整精度消融）**：FP32 LayerNorm、RoPE、QK、softmax、AV、residual、MLP、merger 的独立完整矩阵和正式参考容差尚未完成。单样本隔离候选将 score 与 probability 中间计算提高精度后，在官方语言模型上的 logits 相对 L2 由 `0.36227` 降至 `0.33951`，top-1 仍为 62158；该候选没有应用到生产路径（`phase5_6/candidate_official_language_comparison.json`）。
- **PASS（27 层交叉传播实验，单样本）**：每层均已执行 A=Native(Native input)、B=Native(Official input)、C=Official(Official input)、D=Official(Native input)；`vision_layer_error_matrix.csv` 含 135 组比较，`vision_layer_end_to_end.csv` 保留端到端轨迹。相同官方输入时 B/C 的最大层相对 L2 是第 8 层 0.004133；官方实现固定原生输入与官方输入的输出差异 D/C 在第 26 层为 0.020225，反映累计输入差异，不能单独归因于第 26 层放大。第 0、1、25、26 层相对 L2 分别为 0.003224、0.006976、0.019261、0.020117；误差并非严格单调。第 26 层 max absolute error 为 768，但相对指标受该层输出幅度影响，不能据此断言其因果放大最大。
- **PASS（交叉推理已执行，单样本）**：完整两两 logits 指标见 `cross_logits_matrix.csv`。A=官方视觉+官方语言、B=原生视觉+官方语言、C=官方视觉+原生语言、D=原生视觉+原生语言。A/B 相对 L2 0.36227；A/C 0.24813；B/D 0.18009；C/D 0.19456。A/C 首 token 为 54018，B/D 为 62158。D 与生产路径捕获逐元素相同。固定本例视觉向量时不同语言实现首 token 一致不代表语言模型数值正确；不同参考分母的 L2 不能相加。
- **PASS（视觉输入对官方 MoE 路由的影响，单样本）**：固定官方 BF16 语言模型，只改变官方与原生视觉特征；40 层共 3160 个 token-层位置中 1519 处 top-8 专家集合不同。首个分歧为第 0 层 token 9，输入 ID 248056、图像 mask=1；官方 top-8 为 `[156,8,167,54,17,70,174,115]`，原生视觉输入为 `[156,8,167,54,115,17,38,70]`；官方第 8、9 名路由概率差 `0.000351385`。两次带 hook 的 logits 均与此前对应交叉实验逐元素相同。这里捕获的是 softmax 后路由概率和实际 top-8/权重，而非 softmax 前 logits。见 `official_vision_router_difference.csv` 和 `official_router_cross_summary.json`。
- **NOT VERIFIED（原生 MoE 和语言模型根因）**：`language_layer_error_matrix.csv` 比较全部 40 层已捕获输出，但视觉输入不同，不能据此单独隔离语言实现误差。通过独立观察探针采集原生 router logits、top-8、权重以及 routed/shared 输出；探针不启用会改变专家分组与缓存策略的旧 trace 分支，文字卡首 token 完整 logits 与生产捕获逐元素一致。固定相同原生视觉特征，官方与原生 3160 个 token-层位置中 1460 处 top-8 集合不同，首个分歧为第 0 层 token 12，官方第 8/9 名概率相等；见 `native_official_router_difference.csv` 和 `native_router_summary.json`。两条语言路径的此前状态和计算实现不同，不能据此隔离单一算子影响。固定官方路由、逐专家权重哈希及完整注意力状态仍未采集。
- **PASS（缓存有限实验）**：28-slot 与 8-slot 的固定四步 logits 逐元素一致；缓存替换分别 277、1587 次。只对一张图片和少量步骤成立。
- **PASS（照片语义，三张，65536 pixels）**：最终二进制对猫、汽车、金毛输出原始字符串分别 ` cat\n`、` car\n`、` dog\n`；官方各自首 token 解码文本分别 ` cat`、` car`、` dog`。各原生进程显存峰值采样 11704 MiB，TTFT 分别约 60.63、57.34、58.22 秒。原生 token IDs、EOS 未直接捕获，不能标记 token 级一致。完整原始日志 `phase5_6/qa/native_photos.json`，官方只运行首 token。
- **PASS（六色语义，最终二进制）**：红、绿、蓝、白、黑、黄均输出对应英文颜色词并保留前导空格；原始结果 `phase5_6/qa/native_colors_final.json`。原生 token IDs 和 EOS 未直接捕获。
- **PASS（纯文本有限回归）**：2+2 官方与原生均输出 `4`，原生 stdout 在 `native_text.stdout.txt`；原生 token IDs 和 EOS 未直接捕获。
- **PASS（修复后有限 OCR / 空间关系 / 五轮）**：`HELLO WORLD`、`123456`、`你好世界` 均原样输出、CER 为 0；空间关系输出 ` The square is red, and the blue circle is to its right.`；红图连续五轮为 ` red`、` red`、` red`、` red`、`红色`。日志在 `native_ocr_final.json`、`native_five_turn_final.json`。官方完整对应答案及这些原生 token IDs、EOS 尚未采集。
- **PASS（单图 token 探针等价）**：单张猫图上诊断二进制和生产二进制首 token 全 logits 逐元素一致，stdout 一致；不代表其他样本或所有中间值已经验证，见 `token_equivalence.json`。
- **FAIL（历史默认 800 patch OCR）**：官方输出 `DRT` 后 EOS，原生输出 `DREAM`，都不是期望 `BLUE 42`。区分模型自身 OCR 能力与框架差异。
- **PASS（十张 OCR 的 65536 像素语义，探针限定）**：官方及原生各 10/10 语义正确；实际 token 序列 9/10 一致、原始解码字符串 9/10 一致。BLUE 官方为 ` BLUE`、原生为 `BLUE`，因此该样本 token/字符串不一致而语义一致；不计空格标准化的平均 CER 分别为 0.070 和 0.045，去掉首尾空格后均为 0。保留全体样本、原始 token、EOS、截断及逐条 CER：`ocr_comparison.csv`、`ocr_official/results.json`、`ocr_native/results.json`。原生采集使用独立 token 探针，探针仅对单张猫图完成生产 logits 等价验证；该批次进程峰值 VRAM 未单独采样。
- **NOT VERIFIED**：十张 OCR 在 262144 像素、默认分辨率的完整对照；官方参考与原生完整输出的其它语义样本；正式数值阈值及跨精度后端重复实验。测试图片可重现并有 SHA256：`ocr_cases/manifest.json`。

## 结论和后续

当前证据不足以进入以数值正确为前提的性能优化：视觉 attention 误差、完整端到端 top-1 分歧与语言侧计算和路由差异仍未闭合。位置修复继续保留；不因单样本端到端误差增加而回滚。不得将其余未采集项目标记 PASS。

复现矩阵：

```bash
cd /app/shuwen/neurx
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/summarize_existing.py
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/operator_matrix.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/make_ocr_cases.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/official_ocr_suite.py
/home/shuwen/.venv/bin/python artifact/acceptance/phase5_6_1/native_ocr_suite.py
```

OCR 脚本拒绝覆盖现有输出目录；完整运行需要模型磁盘卸载空间、时间及空闲 GPU。原生当前路径不依赖 PyTorch；Python 仅用于离线实验和官方参考。


逐层交叉注入复现：先运行 `official_cross_layers.py` 及 `native_cross_layers`（参见对应源码和日志；输出目录须不存在或为空），再运行 `merge_cross_layers.py`。运行期间官方 OCR CPU 卸载、部分颜色样本及其他探针存在资源竞争，其耗时不适合作为隔离性能基准。

## 精度路径审计

代码审计：视觉 LayerNorm 以 float 累加均值和方差，使用 `rsqrtf`，结果舍入 BF16；RoPE 以 float 调用 `powf`、`sinf`、`cosf`，结果舍入 BF16；attention 的点积以 float 累加后先舍入 BF16、乘缩放因子后再次舍入 BF16，softmax 使用减最大值及 float 指数/求和，但每个概率在 AV 累加前舍入 BF16，AV float 累加后输出舍入 BF16。QKV 等投影使用 `cublasSgemm`、`CUBLAS_PEDANTIC_MATH`（float 输入和累加，禁止使用 TF32 降低 float32 精度），后续输出的 BF16 舍入见对应 kernel；构建参数包含 `--fmad=false`。这是代码路径审计，不等价于已经完成各阶段的 BF16/FP32 四路量化实验。正式的不同后端容差仍为 **NOT VERIFIED**。

在本样本四路注入中，可对固定官方层测量实际输入扰动的传播：第 26 层输入差异绝对 L2 为 15.9953，官方层输出由该输入差异引起的绝对 L2 为 2029.068，比例 126.85；相对 L2 则由 0.01926 变为 0.02022。由于该层本身输出尺度大，绝对比例不能直接视为相对数值质量恶化 126 倍，亦不能推广到其他扰动或样本。第 0 层输入差异极小（相对 L2 约 `9.38e-6`），其绝对 L2 比例 90.29 对微小分母敏感。完整逐层数据见 `vision_error_propagation.csv`。

官方 BF16 与 FP32 视觉参考均已实跑真实 checkpoint：采用相同的 BF16 舍入输入，并把原 BF16 权重值加载到 FP32 计算路径；相对 FP32，BF16 在第 0、13、26 层及 merger 的相对 L2 分别为 0.004333、0.012143、0.028591、0.037894（`official_bf16_fp32_vision.csv`）。这是单样本、CPU 后端的参考差异，不是正式容差，也不代表生产路径与官方 BF16 已对齐。

第 0 层额外执行了官方 FP32 算子参考：模型权重取同一 BF16 checkpoint 并转 FP32，层入口注入同一官方 BF16 值。相对 FP32 的 attention × V 输出，官方 BF16 相对 L2 为 0.001962，原生为 0.003422；此前相对官方 BF16 的原生误差为 0.003174。其余已采集阶段见 `layer0_official_fp32_comparison.csv`；各阶段在首个入口后有各自上游误差，不构成每个算子逐个共享同输入的四精度实验。


**更正历史 Q4 假设**：对当前实际原生实现进行代码审计，`read_qwen35_expert` 要求 checkpoint 专家张量 dtype 为 BF16，原样复制 BF16 位模式；`MoESession::upload_expert` 将这些位模式直接上传。没有发现这条路径将专家权重量化为 Q4。此前 `phase5_6` 的部分实验 JSON `scope` 和历史报告提及 Q4 的文字属于未经验证的错误标签，不改变其原始 logits 数值；本阶段不沿用该标签。**专家 Q4 量化导致多少误差：不适用于当前已审计路径；逐专家位级哈希仍为 NOT VERIFIED**。

**PASS（有限专家权重位级核验）**：针对同一原生视觉输入时首个官方/原生路由分歧涉及的第 0 层九个专家（1、3、8、25、36、149、167、190、245），原生 checkpoint binding 读取的 gate/up 和 down BF16 切片，与独立 safetensors 读取逐个 SHA256 一致，共 18/18；见 `expert_hash_comparison.csv`。这是读取侧样本核验，非所有层及 GPU 缓存位模式的全面验证。

**FAIL（官方 CPU 与原生 router 的同输入专家选择，单样本）**：对全部 40 层、79 个 token，直接使用原生捕获的同一 BF16 router 输入及同一 checkpoint BF16 gate 权重，运行官方 PyTorch CPU `linear + softmax + topk` 并与原生记录比较。3160 处中 455 处 top-8 集合不同；这 455 处官方和原生的第 8/9 名概率均分别精确并列，且其中 445 处的 256 个 router logits 全部逐元素一致。首个分歧为第 0 层 token 12：专家 36 和 245 的 logits 均为 `-4.53125`；原生显式按专家 ID 升序打破平局，官方 CPU `topk` 选了 245。结果见 `router_same_input_comparison.csv`、`router_same_input_summary.json`、`router_tie_analysis.json`。这建立了该单样本中路由不一致与平局选择的关联；其他 10 处还存在少量 logits 数值差异，不能一概视为仅排序导致。官方 CUDA 后端的平局行为及强制同一路由对最终 logits 的影响未验证，当前没有据此把 CPU `topk` 的特定平局顺序硬编码为生产标准。

**PASS（官方 BF16 CPU 重复性，单样本）**：两次独立运行的 27 层输出及 merger 共 28 个张量逐元素一致（`official_bf16_repeatability.json`）。这是同环境同后端重复性，不涵盖 CUDA 后端，也不能单独确定跨精度正式容差。

**PASS（固定路由干预，有限因果实验）**：独立原生探针按生产原有 ID 重放时，首 token 完整 logits 与生产逐元素一致。随后将 80 个 prefill 层/分块的专家 ID 固定为对原始原生 router 输入、相同 checkpoint gate 权重计算得到的官方 CPU top-k，权重仍从当前原生状态对应概率计算并归一化；与官方 logits 的相对 L2 从 0.33885 变为 0.29646，KL 从 1.92367 变为 0.89002，top-1 仍分别为官方 54018、原生 62158。强制前后原生 logits 相对 L2 为 0.12584。见 `forced_router_comparison.json`。这证明该静态选择干预在此样本有实质影响，但因干预使后续状态改变、路由 ID 未随之重新计算，不能宣称这是官方动态路由或已完全确定端到端根因；不因此硬编码 CPU 平局排序。

官方 CPU 当前实现（PyTorch `TopKImpl.h`）在 256 选 8 时以 `nth_element` 及随后 `sort` 处理，不使用专家 ID 作为平局次序；原生 `partial_sort` 显式按 ID 升序。独立 C++ 候选对已捕获的 3160 个相同输入与概率执行 CPU 算法后，专家集合和顺序各仅剩 1 处与官方 CPU 结果不同（原生产规则为 455 处集合不同）；见 `router_candidate_check.txt`。这只是离线同输入对照，动态执行、CUDA 官方后端和跨样本尚待验证，故尚未更改生产平局规则。

**PASS（动态 CPU 路由候选，单样本）**：使用独立候选二进制动态计算 router 输入与 top-k，仅改变专家平局选择算法；真实文字卡上，相对官方首 token 完整 logits 的 L2 从 0.33885 降至 0.18062，KL 从 1.92367 降至 0.24408，top-1 从原生 62158 改为与官方一致的 54018，top-10 重合由 8/10 变为 9/10（`dynamic_router_comparison.json`）。该二进制未用于生产。单样本改善不是数值验收通过，不能证明 CUDA 官方 top-k 在平局时采用相同顺序；正在补充多图比较。

**PASS（照片首 token，token 探针范围）**：最终权重及隔离 token 探针对猫、汽车、金毛记录首 token ID 分别为 7993、1740、5388，均与各自官方首 token 一致，随后均记录 EOS 248046。生产与探针的完整 logits 等价仅在猫图上逐元素验证；其他照片的探针等价仍属于有限间接证据。

最终位置修复配置下的 27 层单变量消融（`vision_precision_single_changes.csv`）：只去掉 QK score 的两次 BF16 舍入时，merger L2 从 0.02672 降到 0.01932；只去掉 softmax 概率进入 AV 前的 BF16 舍入时为 0.02645。第 13 层分别为 0.01170、0.01343、0.00981，第 26 层分别为 0.02012、0.01673、0.02334，说明误差传播非单调；softmax 本身的减最大值和累加已是 FP32。两者均为隔离候选，尚未应用于生产。
