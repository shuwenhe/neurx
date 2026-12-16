# Task 2.1 设计与边界

已有单 GPU FIFO 和模型互斥不变。第一步只对可确认为 socket 错误的连接执行排队取消：由持有该 fd 的请求线程在调度器等待期间定期检查 socket error；scheduler 在同一锁内检查、删除票号并唤醒后继，保持出队与取消的互斥顺序。socket EOF、FIN、RDHUP 单独出现不触发取消。重置被确认后不能再以该 fd 启动推理。处于 CUDA 调用中的请求只能在调用返回的检查点停止，不得销毁共享 session 或使用 cudaDeviceReset。

该阶段不宣称完整生命周期、运行中取消或普通 FIN 的三秒取消已实现。普通 FIN 和合法半关闭若无额外写入或独立应用层取消信号，在服务端观察上不可可靠区分。可选后续方案包括用户可指定请求 ID 的显式取消，以及经兼容性测试的 HTTP 信息响应探测；二者不能冒充对任意既有 HTTP 客户端完全透明。

## 显式取消协议

按用户选择，客户端在原始请求中提供唯一的 `X-NeurX-Request-Id`（1–128 个 ASCII 字母、数字、`-` 或 `_`）；使用另一 HTTP 连接发送 `POST /v1/requests/{id}/cancel`。活动 ID 冲突返回 409，未知或已完成 ID 返回 404，成功登记取消返回 202。排队中的请求被移除后返回 409 `request_cancelled`；运行中的非流式请求在安全点停止后返回同样的响应；已开始的 SSE 流发送 `request_cancelled` 错误事件和 `[DONE]`。无该请求头的原有 OpenAI 请求不需要更改。

实现使用 shared_ptr 请求上下文和受 mutex 保护的注册表，取消标志使用原子变量。registry 临界区使正常响应完成与取消登记互斥；排队票据的删除和取得执行权由 scheduler 的 mutex 序列化。运行中仅在 prefill/decode 调用边界检查，不强行终止 kernel；取消后持有模型独占锁复位共享缓存状态。RST 仍可自动检测，普通 FIN 不会冒充取消。

服务本身尚无认证或调用者身份隔离；任何能够访问取消端点并知道有效 ID 的客户端均可请求取消。暴露到不可信网络前需要认证和授权。显式取消属于 NeurX 扩展，使用 OpenAI SDK 时可通过额外请求头提供 ID 并使用独立 HTTP 请求调用取消端点。

示例（ID 必须由调用方保证唯一）：

```python
# 原请求（可在工作线程中执行）
client.chat.completions.create(
    model="neurx-qwen3.6-35b-a3b",
    messages=[{"role": "user", "content": "Hello"}],
    extra_headers={"X-NeurX-Request-Id": request_id},
)
# 在独立连接中：POST http://127.0.0.1:8000/v1/requests/<request_id>/cancel
```

取消登记与实际停止不是同一时刻。202 表示登记成功；排队、正在执行和 SSE 请求的停止时间需要查看原请求结果及日志。
