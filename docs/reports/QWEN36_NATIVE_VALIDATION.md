# Qwen3.6 原生推理验收（2026-12-03）

总体状态：**PARTIAL**。原始证据位于 `artifact/build/qwen36_baseline_20261203_091807/`，不得把历史报告当成本轮通过。

| 场景 | 状态 | 本轮证据 |
|---|---|---|
| 1、4、16、32、128 token | PASS | 基线实际输出对应数量，退出 0；128 是单次 |
| 中文、英文 | PASS | 候选同一进程各生成 8 token |
| 连续独立请求 | PARTIAL | 同一进程三个请求退出 0，两次同一中文输出一致；不是并发或长时间压力 |
| 多轮对话 | BLOCKED | CLI 每行 `model.reset()`，不保留对话历史 |
| 长上下文 | NOT TESTED | CLI 固定容量 2048，prompt 加生成受边界检查；尚未对接近该上限的真实生成验收 |
| 显存压力 | PARTIAL | 不足预算拒绝及候选完整模型真实分配通过；未找出其他进程并发压力边界 |
| 长时间运行 | NOT TESTED | 无长期稳定性证据 |
| 独立数值参考 | PARTIAL | 两 token 全模型，top-1 均为 20，logits max abs 0.15625、relative L2 0.009214、无非有限值；样本有限 |
| CUDA 内存检查 | PASS | 实际模型探针 memcheck/initcheck 各退出 0、0 errors |
| 视觉、MTP | NOT TESTED | 本轮未执行，不宣称支持 |

容量纯函数单测通过；预检和真实 checkpoint 绑定回归 9 passed。最初组合回归在 tokenizer 验证因缺失 `artifact/local-inference/array-construction-20261110/diagnostic-compiler/stage1-diagnostic` 失败（1 failed、6 passed），随后为避免另一测试写入旧固定构建目录而中止；未把中止项算作通过。独立参考进程消耗较高主机内存并使用 swap。

正式入口复验：`make inference QWEN35_NATIVE_DIR=artifact/build/qwen36_baseline_20261203_091807/optimized CHAT_MODEL_PATH=/app/shuwen/model/Qwen3.6-35B-A3B CHAT_MAX_NEW_TOKENS=4` 对中文提示输出 4 tokens、退出 0，日志 `optimized_make.log`。这次在参考进程产生 swap 压力后运行，不与交替基准比较速度。
