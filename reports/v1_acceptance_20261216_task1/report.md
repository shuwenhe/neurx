# Task 1：当前 HEAD 新二进制真实推理验收

时间：2026-12-16，Asia/Shanghai。HEAD：`91c3cf1dbedbc9a4e34a286327f6a88a7f1726b4`。验收前工作树干净，见 `git-status-before.txt`、`git-diff-before.patch` 和 `untracked-before.txt`；未覆盖已有构建产物。

| 项目 | 状态 | 本次证据 |
| --- | --- | --- |
| 独立构建 | PASS | `build.sh` 返回 0，输出 `/tmp/neurx-v1-acceptance-20261216/neurx_serve`；`build-output.txt` 包含两条已有未使用 CUDA 函数警告。 |
| 二进制身份 | PASS | SHA-256 `b8bf2a5f4386e9840f894c18ce9ee331a48c17f7659bdb578bdffed9ec3e92c4`；`/proc/356039/exe` 指向上述二进制。 |
| 真实模型 HTTP | PASS | Qwen3.6-35B-A3B；`/v1/models` 200；`2 + 2` 的 completion 返回 200、`2 + 2 equals **4**.`，首次请求 36.698 秒，包含懒加载。 |
| 原始 SSE | PASS | 接收到内容增量、`finish_reason=stop` 和 `[DONE]`；首个内容约 16.610 秒。 |
| OpenAI Python SDK | PASS | SDK 3.69.1，非流式和流式均返回内容；流式收到结束状态。 |
| 服务退出 | PASS | 本次请求结束后 SIGTERM，进程退出码 0；不代表负载下退出已验证。 |

完整输入、输出、服务日志及各 SSE 数据见 `real-model-validation.txt`。测试只覆盖一次短问答，不证明会话隔离、并发安全或长期稳定性。

## 命令

```bash
mkdir -p /tmp/neurx-v1-acceptance-20261216
make -n build-openai-gateway | sed 's@artifact/build/serving_native@/tmp/neurx-v1-acceptance-20261216@g' > reports/v1_acceptance_20261216_task1/build.sh
bash reports/v1_acceptance_20261216_task1/build.sh > reports/v1_acceptance_20261216_task1/build.log 2>&1
sha256sum /tmp/neurx-v1-acceptance-20261216/neurx_serve
NEURX_SERVER_BINARY=/tmp/neurx-v1-acceptance-20261216/neurx_serve NEURX_TEST_PORT=18986 /tmp/neurx-server-v1-venv/bin/python -u tests/inference_server/phase2_binary_validation.py
```
