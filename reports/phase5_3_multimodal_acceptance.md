# Phase 5.3 多模态验收报告

## 基线与证据

- **PASS — Git 保护检查**：开始时为 `main`、HEAD `ab7f6a13f18b71a23ec153cfeea2ca4246640b33`。执行期间外部提交 `d344f17cef7abf79ef04e2804cecbb8811e31353` 出现在 main，包含当时的 Phase 5.2 修改和已生成的 Phase 5.3 证据；本次没有执行提交、切换或重置。最终状态见执行记录。
- **PASS — Phase 5.2 数据归档**：[归档清单](../artifact/acceptance/phase5_3_archive/archive_manifest.json)、[SHA256SUMS](../artifact/acceptance/phase5_3_archive/SHA256SUMS)、模型配置和环境快照均已保存；哈希校验通过。隔离 Python 环境本体未归档，保存了冻结依赖。原始日志未提供的字段不能重建。
- GPU：RTX 4060 Ti 16 GB，驱动 580.196.07；官方参考为独立环境 Transformers 5.15 / PyTorch CPU BF16 SDPA，原生路径为 CUDA。CPU 与 CUDA 的运算顺序并不相同，下面的比较不能声称逐操作同序。

## 视觉数值和原因

- **PASS — 27 层指标计算；BLOCKED — 端到端数值验收**：[逐层 CSV](../artifact/acceptance/phase5_3_analysis/vision_layers.csv)、[完整指标](../artifact/acceptance/phase5_3_analysis/vision_layers.json)、[曲线](../artifact/acceptance/phase5_3_analysis/vision_errors.png) 包含 shape、绝对误差、RMSE、相对 L2、余弦、分布和 NaN/Inf。使用同一 processor tensor，输入 SHA256 `8635def9b10122efb4bdecf446a622e922848d402137c0aec8ad7532d77c2e3d`；333 个视觉权重的 SHA256 见 [权重清单](../artifact/acceptance/phase5_3_analysis/vision_weight_sha256.json)。层 0 相对 L2 0.0032587，层 26 为 0.0280037，无 NaN/Inf；尚无经认可的通过阈值。
- **PASS — 固定输入局部误差定位；BLOCKED — 全链路根因**：对层 26 固定同一层 25 输出，norm1、QKV、attention output、最终层输出相对 L2 分别为 0.00002963、0.00010908、0.00446090、0.00183213。此架构没有视觉 Q/K norm。同一 QKV 的 RoPE 误差为 0.00001385，同一 RoPE 的 attention 为 0.00446058。独立 CUDA 复现表明该固定样本的显著放大来自原生 attention 中 BF16 score/概率舍入与官方 CPU SDPA 的数值路径不同；固定相同 scores 的 softmax 相对 L2 为 0.00000169。[算子数据和说明](../artifact/acceptance/phase5_3_analysis/attention_isolation.json)。此结论不证明全部层漂移或 OCR 错误的根因；没有擅自修改实现或放宽阈值。
- **BLOCKED — Merger 对齐**：原始输出相对 L2 0.0308817，数值差异尚未达到经验证的验收标准。
- **FAIL — resize 逐值一致；BLOCKED — 历史 OCR 根因**：历史 JPEG SHA256 `05f6d0f407ce1485b7cb5258c54a0e7bbc00c37de62a824b6f615a60b619d434`，640×320；解码 RGB 精确一致，resize 后首次发现差异，最大绝对误差 0.00784314，相对 L2 0.000099889。不能由此断定导致 BLUE 42 识别失败。

## 语言输入与 logits

- **PASS — 独立输入重建；BLOCKED — 生产路径完整注入验收**：使用相同官方 merger tensor、真实 tokenizer 和 checkpoint 的文本 embedding 独立重建 79 个 token、55 个视觉 token、注入偏移 4，完整 `[79,2048]` 输入逐值相同。该检查重建了原生规则，不等于捕获生产运行时；attention mask 和实际生产 M-RoPE 仍需全链路验证。Phase 5.2 的固定合成布局 position IDs 精确相同，不能外推到其他布局。
- **BLOCKED — First token logits**：完整官方语言模型 checkpoint 约 71.9 GB，本机内存约 31 GB、swap 8 GB；未运行完整官方模型，未比较官方 top-1/top-5、误差或 cosine。不得以局部模型代替。

## CUDA 安全与显存

- **PASS — Phase 5.2 完整 memcheck**：保留的日志记录退出码 0、0 errors、757.03 秒。详见 [Phase 5.2 报告](phase5_2_multimodal_acceptance.md)。
- **BLOCKED — 完整 initcheck**：本阶段红图完整问答尝试 16.19 秒后退出 1，expert cache admission 分配失败；工具输出 `ERROR SUMMARY: 0 errors` 只覆盖提前终止前，不是通过。请求最低缓存 2013265920 bytes、8 slots，报错时 available GPU memory 7950827520 bytes；运行前整卡 free 13578 MiB。见 [initcheck 证据](../artifact/acceptance/phase5_3_analysis/initcheck/)。不能仅凭这些数据确定额外开销的精确构成。
- **BLOCKED — 高分辨率失败根因和准入优化**：5184×3456 红苹果照片，`max-pixels=262144`，resize 608×416、988 patches、247 visual tokens。此前失败未在本阶段独立重试中复现，因此 allocation failure location、请求字节、碎片及预算错误原因仍未确认；不能声称修复。桌面显存计入整卡基线且未终止桌面进程。不能用整卡峰值冒充进程峰值。

## 性能与图片问答

- **BLOCKED — 完整 Cold Start 基准**：本阶段高分辨率使用独立进程，操作系统页缓存未清空，不代表完全冷启动。每次记录基线和采样的整卡/进程显存、CPU RSS；尚缺低中分辨率三次独立重复及所有细分阶段。见 [高分辨率结果](../artifact/acceptance/phase5_3_analysis/high_resolution/)。Phase 5.2 的单次首轮分别为 70.85 / 109.99 / 207.48 秒，不能代替三次独立冷启动。
- **BLOCKED — Warm Session 同条件基准**：Phase 5.2 同会话多轮上下文增长，不能视为固定上下文的同条件重复；KV 与各细分阶段尚未完整测量。
- **BLOCKED — 完整图片问答验收**：保留六色 6/6、五张新 OCR 保存字符串精确匹配 5/5、照片和绘画的历史结果；历史 OCR 的原始首尾空白因早期 `strip()` 无法追溯，不能报告 raw exact match。歧义犬科不计物种准确率，水果静物画单列；照片输出及截断限制见 [Phase 5.2 报告](phase5_2_multimodal_acceptance.md) 和归档原始结果。历史数据缺失 EOS、finish reason 或 raw stdout 的字段不能补造；达到长度上限且未观察 EOS 不能标为完整回答通过。

## S Native Runtime

- **PASS — AMD64 原生 ELF 基础控制实验**：S `dev-88c2b6c6f` 实际编译并运行原生 ELF；现有 Qwen tensor import、weight session、tensor runtime 和 registry capability 定向脚本通过，范围仅为脚本覆盖内容。
- **FAIL — 当前 C ABI 直接链接实验；BLOCKED — S Native CUDA Driver**：实际 S `extern` 调用 `cuInit` 的常规原生对象生成报 unresolved external function；单元链接亦出现未解析的 mangled 外部符号。手工重命名链接仅生成了 ELF，反汇编显示 S 整数 `0` 以 tagged 值 `1` 传给 C ABI，因而没有运行或冒充 CUDA 调用成功。指针、浮点跨 C ABI、动态库调用、context、allocation、kernel launch 和结果验证均未通过。没有 C++ wrapper 冒充 S host。
- **BLOCKED — S Tensor Runtime 迁移**：先修复外部符号解析及 C ABI 参数/返回值的整数解标记、指针、浮点和动态链接约定；再以直接 S ELF 完成 cuInit、device、context、分配、拷贝、module、launch、回拷和清理的端到端实验，然后设计 Device/Buffer/Tensor/Stream/Event/Allocator。当前不应据此宣称生产迁移完成。
- **PASS — 语言依赖初步审计；BLOCKED — 完整迁移验证**：真实多模态生产 host 位于 `src/runtime/model/` 和 `backend/platform/cuda/` 的 C++/CUDA C++；vision encoder、attention、merger 和 M-RoPE 分别在 CUDA 后端。模型输入脚本和验收脚本为 Python。仓库存在 `src/inference/cache/`、`src/inference/scheduler/` 下的 S KV cache 和 scheduler 实现，但代码存在及局部构建不证明其接管生产路径；权重映射、GPU 内存、MoE 和执行调度的端到端 S 替换仍未验证。

### 高分辨率独立进程结果

| 次数 | 图像预处理 s | Vision s | Prefill s | C++ 首 token s | 整卡峰值 MiB | 进程峰值 MiB | CPU RSS 峰值 KiB | 原始 stdout |
|---|---:|---:|---:|---:|---:|---:|---|
| 1 | 0.244 | 4.335 | 186.057 | 195.558 | 13926 | 11704 | 597996 | ` red\n` |
| 2 | 0.366 | 4.310 | 176.822 | 189.678 | 13172 | 11704 | 595428 | ` red\n` |
| 3 | 0.288 | 4.403 | 185.387 | 198.088 | 15373 | 11704 | 600608 | ` red\n` |

采样峰值是采样期间观测值，不保证捕获瞬时峰值。单 token 的 decode 速率不构成稳定吞吐基准。每次进程退出码均为 0；仍缺请求 allocation bytes、分组件显存和失败点记录。

### 执行冲突记录

- **FAIL — 模型实例串行约束**：第三次高分辨率测试结束后，一个外部 `qwen35_vision_chat` 任务与本次发起的生产输入捕获短暂重叠；本次捕获随即因 expert cache admission 失败退出 1，未产生生产输入和 logits。外部任务也已退出，结果未知，不能排除它受到重叠影响。已保留 [捕获 stderr](../artifact/acceptance/phase5_3_analysis/production_capture_attempt/capture.err)。之后未再启动模型；后续应采用跨进程 GPU 准入锁，并在启动瞬间再次验证所有计算进程。

## 后续工作

1. 明确 GPU 所有权后，用相同图片和提示重新捕获真实生产输入，比较 position、mask 和首 token；建立可承受资源限制的官方全语言模型参考，或继续如实标记 logits BLOCKED。
2. 在不改变层数和语义的前提下验证显式 expert cache 大小是否保持 logits 和输出，再重试完整 initcheck；只有问答成功、退出 0、0 errors 才能通过。
3. 给分配与显存预算添加可核验的分阶段记录，复现历史高分辨率失败后再修复；补齐低、中、高三档同条件独立和 warm 性能样本。
4. 修复 S 编译器外部调用 ABI 后运行直接 CUDA Driver 最小闭环；补齐图片 QA 的 raw output、token 和 finish reason。
