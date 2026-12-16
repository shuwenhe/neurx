# Phase 2：隔离二进制验证

2026-12-16 Asia/Shanghai；HEAD 0d92c7543c94826fb0f15b43150a71da81b83b21。构建脚本为 `/tmp/neurx-server-v1-build/build.sh`，由上一阶段 `make -n build-openai-gateway | sed 's@artifact/build/serving_native@/tmp/neurx-server-v1-build@g'` 生成并运行；产物时间 2026-12-16 09:48:25 +0800。脚本完整命令保留于该路径，未覆盖原构建产物。源码与工作区在本次验证前没有 gateway 修改；构建记录与时间提供来源证据，但并非可复现构建的密码学证明。

运行：`/tmp/neurx-server-v1-venv/bin/python -u tests/inference_server/phase2_binary_validation.py`，返回 0。模型 Qwen3.6-35B-A3B；官方 SDK 3.69.1。

- PASS：进程 /proc/PID/exe 指向指定隔离二进制，SHA-256 如下；GET models、真实非流式、原始 SSE（含 [DONE]）、官方 SDK 非流式与流式全部完成。
- 已加载后 SDK 非流式 8.376 秒；SDK 流式首文本 5.660 秒。原始 SSE 期间各内容片段分时到达。它们是单次观测，非稳定性能基准。
- NOT TESTED：并发、取消、会话隔离和稳定性不由本测试证明。

## 原始输出

```text
binary /tmp/neurx-server-v1-build/neurx_serve sha256 a03b0b7fa889d9c88319cc3e25d37f689dd513d74a3ea9fad344238e924702fe
pid 79483 exe /tmp/neurx-server-v1-build/neurx_serve
models 200 {"data": [{"created": 0, "id": "neurx-qwen3.6-35b-a3b", "object": "model", "owned_by": "neurx"}], "object": "list"}
http 200 seconds 34.59 {"choices": [{"finish_reason": "stop", "index": 0, "message": {"content": "2 + 2 equals **4**.", "role": "assistant"}}], "created": 1797386155, "id": "chatcmpl-neurx-1797386155", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion", "usage": {"completion_tokens": 8, "prompt_tokens": 20, "total_tokens": 28}}
raw_sse [[13.711, {"choices": [{"delta": {"role": "assistant"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [13.712, {"choices": [{"delta": {"content": "2"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [14.046, {"choices": [{"delta": {"content": " +"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [14.384, {"choices": [{"delta": {"content": " "}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [14.73, {"choices": [{"delta": {"content": "2"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [15.052, {"choices": [{"delta": {"content": " equals"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [15.401, {"choices": [{"delta": {"content": " **"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [15.758, {"choices": [{"delta": {"content": "4"}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [16.102, {"choices": [{"delta": {"content": "**."}, "finish_reason": null, "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}], [16.521, {"choices": [{"delta": {}, "finish_reason": "stop", "index": 0}], "created": 1797386176, "id": "chatcmpl-neurx-1797386176", "model": "neurx-qwen3.6-35b-a3b", "object": "chat.completion.chunk"}]] done True
sdk 8.376 '2 + 2 equals **4**.'
sdk_sse [(5.66, None, None), (5.66, '2', None), (5.979, ' +', None), (6.301, ' ', None), (6.63, '2', None), (6.94, ' equals', None), (7.268, ' **', None), (7.592, '4', None), (7.907, '**.', None), (8.269, None, 'stop')]
PASS binary validation
server_exit 0 server_log NeurX OpenAI-compatible server listening on http://127.0.0.1:18976
model=neurx-qwen3.6-35b-a3b native_path=/app/shuwen/model/Qwen3.6-35B-A3B

```

