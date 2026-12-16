# Phase 2：调度器进展

## 设计与修改

`src/serving/native/request_scheduler.h` 提供独立 FIFO 准入，互斥锁和条件变量保证单个模型访问；排队超时、容量限制和 shutdown 唤醒等待者。顺序按取得调度器锁并入队的顺序，而非声称 TCP 到达顺序。`openai_gateway.cpp` 将原来的全局 active 直接拒绝替换为排队；模型仍以原互斥锁保护，每个请求 reset 后重建上下文。队列满返回 429，超时返回 408，关闭返回 503。`--queue-capacity` 默认 32，`--queue-timeout-ms` 默认 600000；只允许 `--max-concurrency 1`。关闭时停止接收、唤醒队列并 join 客户端线程。记录单调时钟的队列进入、开始、首 token 就绪和结束。

这些均为实现描述，不代表端到端验收通过。单模型串行，不是 GPU 并行。当前活动推理不能在 CUDA kernel 内中断；对断连、响应写入、超时和服务退出的端到端行为仍需验证。

## 测试与状态

- PASS：`g++ -std=c++17 -pthread -Wall -Wextra -Werror tests/inference_server/request_scheduler_test.cpp -o /tmp/neurx-phase2-scheduler-test && /tmp/neurx-phase2-scheduler-test` 返回 0，验证 FIFO、超时和关闭唤醒。实现前编译因为缺少 `request_scheduler.h` 失败；不是运行时行为的红灯证据。
- PASS（单次）：三客户端真实模型请求完成并按入队顺序执行；正常退出返回 0。尚未证明负载下关闭。
- NOT TESTED：客户端断连后排队取消、CUDA prefill 中断、会话隔离和长时间稳定性。

当前源码隔离编译命令：`mkdir -p /tmp/neurx-server-phase2-final && sed 's@/tmp/neurx-server-v1-build@/tmp/neurx-server-phase2-final@g' /tmp/neurx-server-v1-build/build.sh > /tmp/neurx-server-phase2-final/build.sh && bash /tmp/neurx-server-phase2-final/build.sh > /tmp/neurx-server-phase2-final/build.log 2>&1`，返回 0；SHA-256 `1be71ec1a9164128aeefac5418209b62046411b837b84f650d357a4bbf9f798a`。构建日志包含两条现有 CUDA 未使用函数警告。

命令：`NEURX_SERVER_BINARY=/tmp/neurx-server-phase2-final/neurx_serve python3 -u tests/inference_server/phase2_concurrency.py`。预热后同时提交 1+2、2+2、3+2，均 HTTP/SSE 成功，输出分别为 `3`、`4`、`5`，无 429；服务正常退出，测试后 GPU 总显存 1558 MiB（未提供请求期间峰值）。下表时间是服务单调时钟毫秒；首 token 为模型 prefill 返回时，而非网络实际接收时间。

| ID | 入队 | 开始 | 首 token 就绪 | 结束 | 排队 ms | 推理 ms | 总 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| chatcmpl-neurx-2 | 3266326 | 3266326 | 3279544 | 3280473 | 0 | 14147 | 14147 |
| chatcmpl-neurx-3 | 3266627 | 3280473 | 3287717 | 3288124 | 13846 | 7651 | 21497 |
| chatcmpl-neurx-4 | 3266928 | 3288124 | 3294912 | 3295221 | 21196 | 7097 | 28293 |

原始日志为 `/tmp/neurx-phase2-concurrency.log` 和 `/tmp/neurx-phase2-concurrency-server.log`。本次仅证明三请求冒烟，不证明会话隔离或稳定性。
