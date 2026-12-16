# Task 2.1 验收报告

最终候选二进制：`/tmp/neurx-v1-task2-1-r6/neurx_serve`；SHA-256 `8400fcd4bbe93727edc60f3481463fb44d5453dd7bf6074b900adb7171629b5c`。HEAD `91c3cf1dbedbc9a4e34a286327f6a88a7f1726b4`；旧二进制和原报告未覆盖。所有下列功能验证均使用真实 Qwen3.6-35B-A3B 和真实 HTTP 服务。

| 验收项 | 状态 | 证据和限制 |
| --- | --- | --- |
| 普通 FIN 排队断连后自动取消 | **FAIL** | `fin-r6.txt` 和 `fin-r6-server.txt`：三秒后 B 仍在队列，随后进入 prefill。用户选择显式取消接口；未将 FIN 等同取消，避免误杀半关闭。 |
| 排队显式取消与 RST | PASS（所测场景） | `timeout-edge-r6.txt` 中 773 次显式取消返回 202/409；`three-r6.txt` 中 B 的 RST 被移除。 |
| TCP 半关闭与三客户端 | PASS（单次） | `three-r6.txt`：B RST，A 正常，排队时执行半关闭的 C 正常。不是 B 普通 FIN 自动取消的证明。 |
| 运行中显式取消与恢复 | PASS（单次） | `running-explicit-r6.txt`：原请求收到 409，下一真实请求 200；取消响应约 11.14 秒。当前 CUDA 调用需先返回。 |
| SSE 断开和显式取消 | PASS（各单次） | `sse-disconnect-r6.txt`、`sse-explicit-r6.txt`：断开后恢复，显式取消返回错误事件和 `[DONE]`。不同 send 错误码尚未逐项覆盖。 |
| 取消与出队的 100 次独立竞态 | PASS（本批） | `repeat100-r6.txt`、`repeat100-r6-summary.txt`：100 次均为 202/409，100 个唯一 ID 各有一次完成记录。 |
| 超时及参数校验终态竞争 | PASS（各一批） | `timeout-edge-r6.txt`：1000 次无不一致；`invalid-race-r6.txt`：100 次无不一致。此前失败与修复见 `implementation.md`。 |
| 活动及排队请求时优雅退出 | PASS（单次） | `shutdown.txt`：B 503 `server_shutdown`，A 200，进程退出 0，约 33.95 秒。 |
| FD 与资源抽样 | PASS（有限范围） | 100 轮模型预热前后 FD 61→61；线程采样 6。GPU/RSS 见 `repeat100-r6-summary.txt`；采样前段曾混入另一个 TSan 进程，不能将总 GPU 占用当作单进程峰值，也不能证明无长期泄漏。 |
| AddressSanitizer | **BLOCKED** | r6 单独运行时真实模型加载返回 503 `out of memory`，见 `asan-r6-solo-client.txt`；没有成功进行模型推理。 |
| ThreadSanitizer | PASS（单次真实模型场景） | 禁用该测试进程的地址随机化后，真实模型 RST 排队取消及活动请求均完成，服务退出 0，日志无 TSan 警告；见 `tsan-r6-noaslr-client.txt`、`tsan-r6-noaslr-server.txt`。此结果不覆盖所有竞态。普通启动曾遇到 `unexpected memory mapping`；先前误并行运行及人为终止见 `implementation.md`。 |
| Compute Sanitizer | **BLOCKED** | 使用已安装注入库并启用子进程跟踪后，在首个受检测 API 前退出，见 `compute-sanitizer-r6-report.txt`。 |
| Task 1 回归 | PASS | `task1-r6.txt`：真实 HTTP、原始 SSE、OpenAI SDK 非流式和流式均通过，服务退出 0。 |
| 全部 CUDA/KV 资源泄漏和其他异常交错 | NOT TESTED | sanitizer 未能完成；100 轮压力测试和 FD 采样无法证明所有 GPU 内存、KV 或长时间泄漏问题已排除。 |

显式接口及调用示例见 `design.md`。当前网关没有认证授权，知道有效请求 ID 的可访问客户端可以取消请求，不应把该接口视为多租户授权边界。慢客户端触发的非阻塞写入 `EAGAIN` 缺少专门背压处理；其余边界见 `implementation.md`。

**Task 2.1 整体未达到完整生产验收：普通 FIN 自动取消 FAIL，ASan 和 Compute Sanitizer BLOCKED，CUDA/KV 长期资源安全未验证。**
