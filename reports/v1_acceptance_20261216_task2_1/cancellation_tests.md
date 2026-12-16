# 真实模型测试与命令

除特别标注外，结果均针对最终 r6，模型路径 `/app/shuwen/model/Qwen3.6-35B-A3B`，二进制 SHA-256 见 `sha256-r6.txt`。原始客户端/服务端输出在本目录的 `.txt` 文件中。

| 测试 | 状态 | 日志 |
| --- | --- | --- |
| 排队普通 FIN | FAIL | `fin-r6.txt`、`fin-r6-server.txt`；B 三秒后仍排队，并获得执行权及首 token。 |
| 真实 A/B/C、B RST、C 半关闭 | PASS（单次） | `three-r6.txt`、`three-r6-server.txt`。 |
| 运行中显式取消与恢复 | PASS（单次） | `running-explicit-r6.txt`、`running-explicit-r6-server.txt`。 |
| SSE 断开、后续恢复 | PASS（单次） | `sse-disconnect-r6.txt`、`sse-disconnect-r6-server.txt`。 |
| SSE 显式取消 | PASS（单次） | `sse-explicit-r6.txt`、`sse-explicit-r6-server.txt`。 |
| 100 次独立出队竞争 | PASS（单批） | `repeat100-r6.txt`、`repeat100-r6-server.txt`、`repeat100-r6-summary.txt`；100 个 202/409，100 个唯一 ID 各一次 finish。资源采样中前段含误并行 TSan，见 `implementation.md`。 |
| 100 个请求在同一次释放附近竞争 | PASS（单批，r4） | `dequeue100-r4.txt`、`dequeue100-r4-server.txt`；100 个 202/409，完整日志 100 条。修复前 `dequeue100-r3-red.txt` 的完整日志只有 11/100。 |
| 1000 次队列超时竞争 | PASS（单批） | `timeout-edge-r6.txt`：773 个 202/409，227 个 404/408。r4 红灯 `timeout-edge.txt` 有 21 次 202/408。 |
| 100 次参数错误竞争 | PASS（单批） | `invalid-race-r6.txt`：99 个 202/409，1 个 404/400。r4 红灯 `invalid-race-r4.txt` 有 99 次 202/400。 |
| SIGTERM，活动 A 和排队 B | PASS（单次） | `shutdown.txt`、`shutdown-server.txt`。 |
| HTTP / 原始 SSE / OpenAI SDK | PASS | `task1-r6.txt`。 |
| 100 次排队取消与 FD | PASS（单批，r3） | `cancel100-warm.txt`：预热后 FD 61→61。首次未预热比较 `cancel100.txt` 失败，基线不同，不能据此认定泄漏。 |

代表性复现命令（运行前确认端口可用）：

```bash
NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r6/neurx_serve NEURX_TEST_PORT=19040 /tmp/neurx-server-v1-venv/bin/python -u tests/inference_server/phase2_binary_validation.py
NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r6/neurx_serve NEURX_TEST_PORT=19035 NEURX_TEST_SERVER_LOG=reports/v1_acceptance_20261216_task2_1/repeat100-r6-server.txt python3 -u tests/inference_server/cancellation/dequeue_race_repeat.py
NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r6/neurx_serve NEURX_TEST_PORT=19034 NEURX_TEST_SERVER_LOG=reports/v1_acceptance_20261216_task2_1/timeout-edge-r6-server.txt python3 -u tests/inference_server/cancellation/timeout_edge.py
NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r6/neurx_serve NEURX_TEST_PORT=19033 NEURX_TEST_SERVER_LOG=reports/v1_acceptance_20261216_task2_1/invalid-race-r6-server.txt python3 -u tests/inference_server/cancellation/invalid_cancel_race.py
NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r6/neurx_serve NEURX_TEST_PORT=19041 python3 -u tests/inference_server/cancellation/shutdown_under_load.py
```

脚本会写服务日志；复跑时应设置新的日志路径以免覆盖证据。其他场景的具体端口和二进制写在对应客户端日志中。
