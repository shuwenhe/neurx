# Qwen3.6 Runtime 架构审计（2026-12-03）

状态 **PARTIAL**：源码审计；完整多轮和多会话隔离须另行实测。起始 main HEAD `d898e7e8918ed48bd1e5d4152ed7e90808c5481c`，工作区快照与 SHA 在 `artifact/build/qwen36_phase3_20261203_104812_KVfI1i/`。

- CLI 在输入循环前构建一个 `Qwen35ModelSession`，一次打开 checkpoint、绑定 40 层和 LM head；每行 `reset()`，不会每行重新构造模型。
- Session 是模型权重、工作缓冲、完整层栈和单一序列状态的共同所有者，并非权重与序列分离的服务架构；`prefill` 可在非空状态追加 token，`decode` 要求已有状态，超限拒绝。
- Full Attention 每层持有 K/V 设备内存和 past 计数；reset 同步设备并将 past 清零，逻辑失效旧 KV，但不清零整个缓冲区。DeltaNet 每层持有 recurrent FP32 state 和 BF16 convolution history；reset 清零它们并把 past 置零。
- MoE 缓存属于每层 `MoESession`，完整层 reset 只重置 mixer，所以同一个模型对象跨独立请求复用专家权重缓存；不同模型对象不共享此缓存。28 是在预算和空闲显存允许下的上限。
- 每个 `Qwen35ModelSession` 具有独立 stack，但会重复模型权重和工作区；双模型能否同时放入当前设备和数值隔离未在本轮证实。单对象的 mutex 使单次调用串行，不提供可切换的多序列状态或跨调用对话级互斥。
- 使用大量默认 CUDA stream kernel、同步拷贝和 `cudaDeviceSynchronize`，不是已实现的并发调度。无请求取消、队列或 continuous batching API；reset 可用于故障后的状态恢复。`prefill`/`decode` 出错后需 reset。
- CLI 每行重置，并在达到输出上限时不将最后一个生成 token 消耗到模型中；简单移除 reset 不能正确保留完整对话。原生 tokenizer 构造聊天边界，官方模板涉及历史 assistant 与 thinking 字段，需要显式验证 token 序列。

## 本轮最小实现与服务化方向

新增 opt-in `NEURX_CHAT_MULTITURN=1`：在同一个模型对象上追加完整的上轮剩余 token、结束边界和新 user/assistant 前缀；`/reset` 清除模型序列和 framing，默认模式继续逐行 reset。达到输出上限时最后一个已显示 token 尚未送入 decoder，framing 将其留到下一轮；自然 EOS 时追加结束边界。计数 `session_tokens` 是已消费 token，不含可能待消费的最后 token。输入、已消费历史与生成共享容量，拒绝超限，不静默截断。增量保留原始生成 token；与官方模板在裁剪空白、工具调用、thinking 重写等复杂场景的普适等价性尚未建立。

服务化建议（**NOT TESTED / 未实现**）：将 checkpoint、固定 GPU 权重和专家缓存从当前整合对象中拆为不可变 model owner；每个 session 单独持有 attention KV、DeltaNet state/history、长度、framing、失败/取消状态；由预算管理器在创建前测量并预留强制内存与余量。先采用单 GPU 队列和单执行者，在 token/chunk 边界检查取消，失败后标记不可用直到 reset；保证被取消请求不会把部分状态当作已完成。HTTP 控制层可在此后包装原生执行器和流输出；异步请求、超时、批处理、连续批处理和不同 CUDA stream 需独立设计及验收，不能以 Python 替代原生计算。当前无此服务或调度能力。
