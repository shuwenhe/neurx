# Qwen3.6 原生多轮验收（2026-12-03）

状态 **PARTIAL**。本轮工作目录 `artifact/build/qwen36_phase3_20261203_104812_KVfI1i/`。通过 `NEURX_CHAT_MULTITURN=1 make inference ...` 显式开启；每行是同一会话的下一轮，`/reset` 清除对话。默认不设置时保留单轮逐行 reset 行为。`session_tokens` 表示模型已消费的 token，达到输出上限时最后显示的 token 留待下一轮消费，因此计数不包含该 token。

**PASS（本轮样例）**：基线单轮程序对 Alice 后的提问回答不知姓名；候选三轮依次回答 Alice、Alice 和开头告知了 Alice，单次模型初始化，长度 28、53、87，退出 0。另一次 10 轮单模型运行中，第 2 和 5 轮回答 Alice，第 4 轮回答 Paris，第 7 轮回答 green，第 9 轮回答 Rex，第 10 轮回答 Alice 和 Paris；最后长度 272，退出 0。结果是生成文本，没有硬编码模型回复。

**PASS（数值样例）**：39-token 对话，增量与 reset 后一次完整 prefill 的真实模型 logits 最大绝对差为 0。原生 token 构造与本机 Transformers checkpoint 官方模板在两轮样例、`preserve_thinking=true`、`enable_thinking=false` 下 39 个 token ID 完全一致；首次对照脚本错误地把返回字典当列表，保留失败日志，修正后及固化 unittest 通过。framing 测试先因缺文件失败，后通过，并通过 ASan/UBSan。

**PARTIAL**：验证仅覆盖文本、greedy 和有限提示；历史保留原始生成 token，官方模板可能对历史回复空白、thinking、工具调用重写；尚未证明这些情况的通用模板等价。尚无共享模型的多会话服务、自动历史截断、动态扩容或取消。
