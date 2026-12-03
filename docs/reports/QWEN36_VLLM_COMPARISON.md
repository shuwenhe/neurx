# Qwen3.6 与 vLLM / SGLang 对比（2026-12-03）

状态：**BLOCKED**。本机有源码目录，但参考环境 `PYTHONPATH=/app/shuwen/vllm ... from vllm import LLM` 因缺少 `cloudpickle` 失败；SGLang 导入因缺少 `pybase64` 失败。源码存在不代表完整依赖和编译扩展可用。当前模型 BF16 权重约 71.9 GB，超过 16 GB GPU，公平对比还需验证各引擎的同精度权重卸载策略及其实际可运行性。

| 指标 | NeurX | vLLM | SGLang |
|---|---|---|---|
| 模型绑定、TTFT、prefill、decode、显存及 RSS | 见本轮基线和优化报告 | BLOCKED | BLOCKED |
| 多请求吞吐 | NOT TESTED | NOT TESTED | NOT TESTED |

**NOT TESTED**：同一 GPU、模型、BF16、输入输出 token、batch、卸载方式和缓存条件下的对比；无法据此声称任何引擎更快。后续需建立隔离、可复现且依赖完整的环境，记录版本、加载策略、token ID、EOS、采样及 warmup，再进行相同条件测试。
