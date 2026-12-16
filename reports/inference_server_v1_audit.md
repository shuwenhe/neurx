# NeurX Inference Server V1.0 现状审计

审计时间：2026-12-16（Asia/Shanghai）。本报告区分源码观察与实际运行证据。

## 工作区和环境

- HEAD：`0d92c7543c94826fb0f15b43150a71da81b83b21`，分支 `main`。此前已有 `makefile` 修改（1 行替换）和未跟踪目录 `artifact/acceptance/phase7_0/`；均应保留。
- `build/` 中已有构建产物；`artifact/build/serving_native/` 已有 `neurx_serve`、`openai_gateway_fake_backend` 和 `serving_socket.o`。其存在不证明当前源码可重新构建或端到端通过。
- `nvidia-smi`：RTX 4060 Ti，驱动 580.196.07，CUDA 13.0，1496/16380 MiB 已占用；进程为桌面及图形应用。`ps aux | grep -E 'neurx|qwen35' | grep -v grep` 无匹配。未终止进程。
- 模型目录存在，包含 26 个 safetensors 分片；目录大小约 67 GiB。存在不等于模型已成功加载。

## 会话与推理

- `backend/platform/cuda/qwen35_model_session.h` 定义单序列 `Qwen35ModelSession`，构造时接收模型目录、上下文、预填充分块和显存预算；`prefill`、`decode` 返回 logits，`reset` 清理序列状态，执行失败后须重置。接口未声明线程安全，不应无保护共享 KV 状态。
- `backend/platform/cuda/qwen35_chat.cpp` 在进程中创建一次 tokenizer 和 session；从 generation config 读取 EOS，调用 prefill/decode 和 greedy 逐 token 输出。`Qwen35Conversation` 维护多轮状态和 `/reset`。模型和 GPU 资源由 session 生命周期管理。
- `src/serving/native/openai_gateway.cpp` 懒加载一次 tokenizer 和 session，并以互斥锁保护模型；每个请求先 reset，完整 messages 重建上下文。流式分支在每次 decode 后写 SSE；代码存在不代表真实流式验收通过。

## HTTP 与差距

- C++ gateway 使用 `serving_socket` 监听、读取 HTTP，使用 nlohmann JSON，包含 `/v1/models`、`/v1/chat/completions`、SSE 和多模态代码。`makefile` 的 `build-openai-gateway` 直接覆盖已有 `artifact/build/serving_native` 产物，因此本审计没有运行该目标。
- 并发目前以 atomic 标志直接拒绝第二个请求（429），不是请求队列；`--max-concurrency` 解析但未用于调度。未知请求字段可能被忽略；temperature 只接受 0，top_p 只接受 1。流式开始后的异常处理仍尝试发送 HTTP 错误响应；断连和线程退出路径需要验证。图像路径、stop、UTF-8 分片和请求解析也需要针对性验证。
- `test/openai_sse_streaming_test.py` 自述只测试 fake backend，不能作为真实服务或模型证据；`test/openai_sdk_test.py` 要求已运行的服务。

## 验收状态与下一步

| 项目 | 状态 | 证据或原因 |
|---|---|---|
| Git、GPU、源码静态审计 | PASS | 上述命令实际执行；源码结论仅限静态检查 |
| 当前源码编译 | PASS | `make -n build-openai-gateway | sed 's@artifact/build/serving_native@/tmp/neurx-server-v1-build@g' > /tmp/neurx-server-v1-build/build.sh && bash /tmp/neurx-server-v1-build/build.sh` 返回 0；输出在 `/tmp/neurx-server-v1-build/`，未覆盖原产物；两条未使用函数警告。 |
| 假后端协议冒烟 | PASS | `python3 test/openai_sse_streaming_test.py /tmp/neurx-server-v1-build/neurx_serve /tmp/neurx-server-v1-build/openai_gateway_fake_backend` 返回 0，输出 `PASS: HTTP health, models, and SSE protocol fake backend`。该测试不验证真实服务推理。 |
| 已有二进制：模型列表与真实非流式请求 | PASS | `artifact/build/serving_native/neurx_serve --model /app/shuwen/model/Qwen3.6-35B-A3B --served-model-name neurx-qwen3.6-35b-a3b --host 127.0.0.1 --port 18973`；GET `/v1/models` 返回 200；POST `What is 2 + 2?`，`temperature=0`、`max_tokens=16` 返回 200，内容 `2 + 2 equals **4**.`，20 prompt tokens、8 completion tokens，首次请求 51.31 秒（包含模型加载）。测试脚本结束了自己启动的服务。 |
| 已有二进制：官方 SDK、真实 SSE | PASS（单次冒烟） | `/tmp/neurx-server-v1-venv` 中 `openai==3.69.1`，调用本机 18974 端口；models 返回指定模型，非流式返回 `2 + 2 equals **4**.`（55.29 秒含加载）；流式收到 10 个 chunk，首个文本 `2` 于 22.19 秒，随后文本分时到达，28.40 秒收到 `stop`。仅证明这次调用，未验证断连或原始 `[DONE]` 字节。 |
| 请求校验 | PASS（部分） | 隔离编译的 `/tmp/neurx-server-v1-build/neurx_serve` 以不存在的模型路径启动，分别提交非法 JSON、空 messages、错误模型，均返回 HTTP 400。未调用 GPU。 |
| 并发排队、隔离、稳定性、性能、多模态 | NOT TESTED | 尚无本次运行证据；源码显示并发目前拒绝而非排队 |

最小方案：复用现有 gateway 与单一 session，先以隔离输出构建并跑真实请求；再以测试驱动修复请求验证、队列、SSE/断连及生命周期，分别记录真实模型、SDK、稳定性和公平基准的结果。

SDK 环境命令：`python3 -m venv /tmp/neurx-server-v1-venv && /tmp/neurx-server-v1-venv/bin/pip install openai`。上述 SDK 测试使用现有二进制，而非新构建的二进制。无可比较的 prefill、decode、队列及公平对照基准；不要从单次耗时推断吞吐量。
