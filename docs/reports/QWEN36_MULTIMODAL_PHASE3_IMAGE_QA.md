# Phase 2/3 原生图片问答

实验性端到端推理 **COMPLETED**；正式语义验收与生产就绪 **NOT VERIFIED**。真实 checkpoint，生产 C++/CUDA 路径；未用 PyTorch 执行模型计算。

HEAD `2c8934d74bec41aed751599446b92def081d5322`；模型 `/app/shuwen/model/Qwen3.6-35B-A3B`。模型、tokenizer 和图片 SHA-256 见同名 JSON。所有图片问答进程退出码均为 0。

实际入口示例：

```bash
printf 'What is the dominant color in this image? Answer with one word.\n' | python3 scripts/qwen35_image_chat.py /tmp/neurx_native_multimodal_phase2/red.png --model /app/shuwen/model/Qwen3.6-35B-A3B --max-new-tokens 8 --max-pixels 65536 --binary /tmp/neurx_native_multimodal_phase2/qwen35_vision_chat
```

图像预处理受限为最大面积 65536，保持比例；不是强制 32×32。横向文字卡经 resize 为 352×160、grid `[1,10,22]`，220 patch、55 visual token。

| 样例 | 真实输出 | 评估 |
|---|---|---|
| red | red | 正确 |
| green | green | 正确 |
| blue | blue | 正确 |
| circle | circle | 正确 |
| square | square | 正确 |
| triangle | triangle | 正确 |
| text | blue42 | 原样不一致；忽略大小写和空格后匹配 |
| scene | The main objects in this image are:  1. **Two weathered wooden posts** – These | 提到两根柱；20 token 截断，木质材料未证实 |

真实照片 `/usr/share/backgrounds/Clouds_by_Tibor_Mokanszki.jpg` 可见天空、倒影和两根突起柱；不能仅凭图片断定材质。逐例 prompt、哈希、退出码、原始输出、延迟及峰值采样见 JSON 和 `/tmp/neurx_native_multimodal_phase2/qa_batch.json`。

视觉因果性：同一提示下红图首 token 为 `red`（2438），蓝图为 `blue`（6105），全部 248320 logits 比较 max abs 10.5625；红图视觉 embedding 清零后为 `Black`（5068，max abs 9.84375），将完整扁平视觉向量反转后为 `black`（3565，max abs 10.25）。纯文本首 token `Green`（18978），max abs 17.6875；该对照序列和位置不同。各组 logits 均有限。日志 `causality.stdout` 和 `causality.stderr`。测试专用观测副本直接检查实际 prefill 输入，64 个视觉 token 分两批注入，逐元素 mismatch 0；这不足以证明官方 MRoPE/decode 全部语义。

性能：视觉阶段约 1.83–1.94 s；C++ 首 token 约 61.61–78.75 s，LLM TTFT 约 51.27–67.09 s；所测 decode 约 0.55–1.12 token/s。7 个批量样例按进程采样的 GPU 峰值均为 11704 MiB，采样可能低估真实峰值；红图仅有设备级采样。

完整图片问答 memcheck 已实际启动，但近六分钟仍未结束，为继续其余检查而中止，故不构成通过；其余安全状态见 Phase 1.3 报告。未发现已确认生产 CUDA 缺陷。Layer 0/Encoder 数值、官方预处理完全等价、MRoPE、完整问答安全及历史文本回归仍未验证。

安全检查：真实受限图片 Encoder、短 multimodal prefill 与 merger 的 memcheck/initcheck 各自实际执行并报告零错误。短图片问答 memcheck 运行近六分钟后中止，initcheck 也在完成前中止，两项均 NOT VERIFIED；不将其他范围的结果冒充完整问答安全验收。

门禁：`make qwen36-vision-preprocessing-acceptance`、`make qwen36-vision-merger-acceptance`、`make qwen36-multimodal-prefill-acceptance` 的 GNU make 退出码均为 2；对应脚本以 2 表示范围尚未完成，所含生产测试子进程退出 0。新增图片 QA 入口只覆盖单张红图，不能替代整个语义和安全门禁。

文本固定 prompt 的新版本基线记录见 [JSON](QWEN36_TEXT_BASELINE_PHASE2.json)：四个 greedy token，退出 0，logits 均有限；这是新基线，历史文本回归 NOT VERIFIED。

## 验收状态和剩余工作

| 项目 | 状态 | 依据及缺口 |
|---|---|---|
| 图像预处理 | NOT VERIFIED | 五组独立 patch 布局对照通过；官方 fast resize 逐像素等价未确认。 |
| Patch Merger | NOT VERIFIED | 六权重设备回读一致、四组数值对照、五种故障筛查；完整 FP64 和逐阶段误差契约缺失。 |
| Encoder 数值 | NOT VERIFIED | 真实图连续独立 27 层已运行；最终误差尚无正式界，逐 token norm 和完整 CUDA event/峰值统计缺失。 |
| Multimodal prefill | NOT VERIFIED | 生产输入视觉向量已直接观察，五项拒绝测试通过；官方位置、mask、cache 和 decode 数值对照缺失。 |
| 实验性 Image QA | COMPLETED | 8 个真实输入均运行，6 个简单颜色/形状正确；文字和场景局限见上表。 |
| 正式语义 QA | NOT VERIFIED | OCR 原始字符串不完全一致、场景输出截断，样本覆盖有限。 |
| 全链内存安全 | NOT VERIFIED | 组件检查零错误，完整 QA 两种 sanitizer 未完成。 |
| 历史文本回归 | NOT VERIFIED | 本轮创建了新的固定 baseline，缺历史同配置对照。 |
| 生产就绪 | NOT VERIFIED | 以上未关闭的验收债务仍在。 |

Phase 1.2 的七项固定样本结构筛查、六组独立 27 层实验、324 项权重身份核验与已有报告保留；Layer 0 数值验收 NOT VERIFIED，Phase 1.2 正式验收 BLOCKED。当前结果支持实验性原生多模态推理，不证明全域数值或生产可靠性。Reference C 的 QK、Scale、Softmax、Residual1/2、逐阶段有限域契约未在本轮关闭。

`make qwen36-image-qa-acceptance` 已实际独立构建并运行：红图输出 `red`，被测进程退出 0，门禁脚本返回 2（其声明的完整范围尚未覆盖），GNU make 返回 2。原始日志 `image_qa_make.log` 与 `image_qa_gate/result.json`。
