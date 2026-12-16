# Task 2.1 原始实现审计

HEAD `91c3cf1dbedbc9a4e34a286327f6a88a7f1726b4`。工作区在本任务开始时包含 Task 1 和 Task 2 未跟踪的报告目录；已保留。基线使用 SHA-256 `b8bf2a5f4386e9840f894c18ce9ee331a48c17f7659bdb578bdffed9ec3e92c4` 的 Task 1 二进制。详见 `git-status-before.txt`、`baseline-disconnect.txt`、`baseline-server.txt`。

1. `main` accept 后每连接创建一个线程；`handle_client` 读取完整 HTTP 请求。没有独立 RequestContext；排队后才产生响应 ID。
2. `POST /v1/chat/completions` 调用 `RequestScheduler::acquire`；该方法持 mutex 生成 ticket 并排队，排在首位且 active 为 false 时原子出队，设置 active，获得唯一执行权。
3. 每连接线程负责该请求的 HTTP 读写、排队、推理和响应。队列持有 ticket 而非请求对象；没有取消标记或连接监听。队列满才返回 429，不能推断历史版本的根因。
4. scheduler 通过 RAII 在处理完成后 release；另有 `model_mutex` 序列化 `ensure_model` 和实际模型访问。每请求对共享 Session 执行 `reset()` 后用客户端完整消息重建上下文；没有每会话持久 KV 快照。`Qwen35ModelSession::Impl` 长期持有 stack 和 GPU 分配，reset 复位缓存状态，不等于逐请求销毁显存。
5. prefill / decode 持有 Session 内部 mutex；`run()` 完成 CUDA 到主机的 `cudaMemcpy` 后才返回，gateway 的 prefill 返回和各 decode 返回之间可作为取消检查点。prefill 内无取消接口，不能在 kernel 中强行释放资源。
6. SSE `send_all` 写失败抛异常，当前 catch 停止后续生成并 release，但没有取消状态、计数或时间；非流式仅在生成完成后写响应，运行时断连不会停止生成。
7. 等待 `acquire` 的线程不读 socket；它只因到达队首、超时或 shutdown 唤醒。正常 FIN 和半关闭都产生读侧 EOF，不是可靠的取消证明。RST 或后续写入错误是更强信号。
8. SIGTERM 设置全局运行标志，主线程结束监听，scheduler shutdown 唤醒队列并 join 工作线程；已执行的 prefill/decode 不被中断。负载下终止及异常路径尚未实测。

复现：`python3 -u tests/inference_server/cancellation/baseline_disconnect.py`；B 关闭后三秒队列长度仍为 1（FAIL）。完整进程退出及 GPU 执行证据见上述日志。

协议约束：[RFC 9293 §3.6.1](https://www.rfc-editor.org/rfc/rfc9293.html#section-3.6.1) 说明 TCP 两个方向独立关闭；[RFC 9112 §9.6](https://www.rfc-editor.org/rfc/rfc9112.html#section-9.6) 说明 HTTP 客户端半关闭不表示不再需要响应。被动观察 FIN、EOF、RDHUP 或可写状态，不能在客户端保持接收半关闭和完全关闭但尚未向其写数据之间提供通用可靠区分。需要明确取消信号、可证明的 RST/写错误，或应用层探测；任何探测都需验证现有客户端兼容性，不能将推测当事实。
