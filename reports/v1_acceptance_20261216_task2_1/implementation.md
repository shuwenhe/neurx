# 实施记录

1. 基线：真实 Qwen 排队 RST 测试应失败。
2. 在 socket 层提供非阻塞、仅检查明确 socket error 的能力；保留 FIN 半关闭。
3. scheduler 在互斥锁下定期检查取消并移除票号；接入 gateway，确保取消时不执行模型。
4. 独立构建并以同一真实模型测试回归 RST、半关闭、普通 HTTP 和 SSE；保留构建哈希和原始日志。
5. 普通 FIN、活动取消、完整生命周期及余下验收若未实际实现或验证，标为 FAIL 或 NOT TESTED，不据此声称 Task 2.1 完成。

## 当前候选版本

- `request_scheduler.h`：周期性读取取消条件，持队列锁从等待队列删除被确认取消的票据；通过原有 RAII 释放唯一执行权。
- `serving_socket.c/.h`：非阻塞检测 `POLLERR/POLLNVAL`，不将 FIN、EOF 或 RDHUP 直接视为取消。
- `openai_gateway.cpp`：请求 ID 注册、显式取消、独占 Session 安全检查点和复位；新增取消总数及队列等待统计。当前没有完整的可查询请求状态机、取消成功/失败分类指标或独立持久 KV 快照。
- 中间候选二进制 `/tmp/neurx-v1-task2-1-r4/neurx_serve`；SHA-256 `20b970956a8a25ef1b5b4503c12ee5d87fb28dfe082f1783e58334a03bc18aae`。构建命令见 `build-r4.sh`，输出见 `build-r4-output.txt`。r4 额外将请求日志整行加锁，避免并发交错。

潜在竞态仍需进一步验证：取消与超时、请求校验错误或写失败的终态竞争，尚未通过要求的 100 次出队边界测试。普通 FIN 不触发自动取消；客户端应使用显式取消接口。尚不可宣称生产级验收通过。

## 工具检查

r4 中间版本的 ASan、TSan 均通过独立编译（`build-r4-asan.sh`、`build-r4-tsan.sh`）；r6 的两种插桩版本也独立编译成功。ASan 运行命令：

```bash
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r4-asan/neurx_serve NEURX_TEST_PORT=19026 NEURX_TEST_SERVER_LOG=reports/v1_acceptance_20261216_task2_1/asan-r4-server.txt python3 -u tests/inference_server/cancellation/queued_rst.py
```

服务返回 503 `model not ready: out of memory`，脚本退出 1；因此不能检查真实推理中的 ASan 内存问题。一次更早的 ASan 尝试由于脚本未向主线程传播 HTTP 503 而误打印 PASS，已修正脚本；`asan-client.txt` 保留该无效结果，不得当作通过。

TSan 使用相同测试，`TSAN_OPTIONS=halt_on_error=1` 和 `/tmp/neurx-v1-task2-1-r4-tsan/neurx_serve`，服务退出 66；`tsan-r4-server.txt` 为 `FATAL: ThreadSanitizer: unexpected memory mapping`。Compute Sanitizer 命令和退出见 `compute-sanitizer-r4-client.txt`、`compute-sanitizer-r4-report.txt`；已指定 `/usr/lib/nvidia-cuda-toolkit/compute-sanitizer` 注入目录并启用 `--target-processes all`，仍在第一个受检测 API 调用前退出。上述首次尝试均未通过；TSan 后续成功的受限结果见下节。

## 终态竞态修复

r4 密集真实 HTTP 实测发现 1000 次超时边界中 21 次为 202/408，`timeout-edge.txt`；r5 在同一注册表锁下决定超时与显式取消的终态，1000 次重测无不一致，见 `timeout-edge-r5.txt`。真实模型预热后，r4 参数校验竞态 100 次中 99 次返回 202/400，见 `invalid-race-r4.txt`；r6 将 JSON/参数错误及模型加载失败纳入终态裁决，100 次重测无不一致，见 `invalid-race-r6.txt`。r6 在 send 出现 EPIPE、ECONNRESET 或 ECONNABORTED 时进入取消清理路径；各错误码的注入式分支未逐项验证。

r6 候选二进制 `/tmp/neurx-v1-task2-1-r6/neurx_serve`；SHA-256 `8400fcd4bbe93727edc60f3481463fb44d5453dd7bf6074b900adb7171629b5c`。`build-r6.sh` 和 `build-r6-output.txt` 保存构建过程。r6 的 100 轮真实模型竞态已完成并通过；`repeat100-r6-summary.txt` 核对 100 个唯一 ID 均各有一次结束记录。资源采样的早段受到下述误并行进程干扰。

注意：为避免日志覆盖，原 `timeout-edge-server.txt` 在本次重跑 r5 时曾被覆盖；r4 失败的完整客户端输出保留于 `timeout-edge.txt`，r5 服务日志另存 `timeout-edge-r5-server.txt`。未覆盖 Task 1/2 原始报告。

r6 竞态长测启动后，TSan 测试曾误与之并行启动，两个独立进程短暂使用同一 GPU；为保护主长测，在 SIGTERM 后终止了独立 TSan 进程（退出 -9）。`tsan-r6-client.txt`、`tsan-r6-server.txt` 记录该无效测试。该时段 GPU 资源采样受干扰，不能作为单进程显存趋势证明；必须等主测试结束后单独重试 TSan。

## 仍需处理的边界

- `send_all` 的非阻塞 socket 在 `EAGAIN` 时仍按一般写错误处理，并未实现有界等待和背压；未完成慢客户端回归。EPIPE/ECONNRESET/ECONNABORTED 已归类为取消，但没有逐错误码制造真实写入失败的覆盖证据。
- 当前上下文以原子取消标志与 registry 的 terminal 位表达生命周期，并非完整的 CREATED/QUEUED/RUNNING 等状态机；正常成功的终态与取消登记使用同一锁仲裁，异常响应边界已通过两项定向压力测试，但无法由此证明所有交错或重复响应问题均不存在。
- 显式取消接口目前沿用服务现有无认证模型。不要将它作为多租户授权边界。

## TSan 后续重试结果

GPU 空闲后普通 TSan 再次报 `unexpected memory mapping`。对单个测试进程使用 `setarch x86_64 -R` 后，r6 成功运行真实模型的 RST 排队取消和活动请求；`tsan-r6-noaslr-client.txt` 返回 0，服务退出 0，`tsan-r6-noaslr-server.txt` 无 TSan 警告。包装脚本 `tsan-r6-noaslr-wrapper.sh`，测试命令：

```bash
TSAN_OPTIONS=halt_on_error=1 NEURX_SERVER_BINARY=/tmp/neurx-v1-task2-1-r6-tsan-noaslr NEURX_TEST_PORT=19049 NEURX_TEST_SERVER_LOG=reports/v1_acceptance_20261216_task2_1/tsan-r6-noaslr-server.txt python3 -u tests/inference_server/cancellation/queued_rst.py
```

这是该测试场景的 PASS，不是全部代码无竞态的证明。ASan 使用同样方法仍返回模型加载 `out of memory`（`asan-r6-noaslr-client.txt`）。Compute Sanitizer 使用 `setarch`、注入目录和子进程跟踪仍在首个受检测 CUDA API 前退出（`compute-sanitizer-r6-noaslr-report.txt`）。
