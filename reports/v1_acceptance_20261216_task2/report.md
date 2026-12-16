# Task 2：当前 HEAD 调度器检查（进行中）

二进制 `/tmp/neurx-v1-acceptance-20261216/neurx_serve`；SHA-256 `b8bf2a5f4386e9840f894c18ce9ee331a48c17f7659bdb578bdffed9ec3e92c4`，对应 Task 1 构建。

- PASS（单次）：`NEURX_SERVER_BINARY=/tmp/neurx-v1-acceptance-20261216/neurx_serve NEURX_TEST_PORT=18988 NEURX_TEST_SERVER_LOG=reports/v1_acceptance_20261216_task2/concurrency-server.log python3 -u tests/inference_server/phase2_concurrency.py` 返回 0。预热后 3 个真实并发客户端都完成 SSE，内容分别为 3、4、5；按提交顺序获得首 token，进程正常退出。详见 `concurrency.txt` 和 `concurrency-server.txt`。这不是 10 并发或长期稳定性的证据。
- FAIL：`python3 -u reports/v1_acceptance_20261216_task2/queued_disconnect_probe.py` 返回 1。第二个请求入队后客户端关闭，3 秒后队列仍有 1 个请求，且日志显示该请求随后执行了 prefill 和生成。详见 `queued-disconnect.txt` 和 `disconnect-server.txt`。
- 代码审查：当前 429 发生在 `RequestScheduler::acquire` 判断等待队列达到容量时；默认容量 32。当前 HEAD 没有发现“仅因第二个请求并发就拒绝”的逻辑；FIFO 准入以及 `model_mutex` 保证当前模型访问串行。未验证先前历史版本的 429 根因。
- PASS（单次）：`python3 -u reports/v1_acceptance_20261216_task2/halfclose_probe.py` 返回 0。客户端发送完整请求后 `shutdown(SHUT_WR)`，仍收到真实模型的 HTTP 200 和回答；见 `halfclose.txt`、`halfclose-server.txt`。
- NOT TESTED：当前 HEAD 的排队超时、活动请求取消、负载下退出、跨请求 KV 隔离。

TCP 的读侧 EOF 也可能是客户端合法关闭发送方向后继续等待响应，不能仅凭 FIN 无条件推断取消。当前没有修改生产代码，也没有将本次复现当作修复。Task 2 整体仍未完成。
