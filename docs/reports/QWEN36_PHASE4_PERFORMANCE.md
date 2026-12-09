# Phase 4 性能观察

**Performance Acceptance: NOT VERIFIED。** 本轮只是独立请求的端到端计时，并没有完成 CUDA event 分阶段 profiling，也未实施或宣称 MoE 优化。每个请求分别加载模型，不是 warm request。具体逐例数值见同名 JSON，GPU 峰值为每 0.5 秒采样的进程占用，不是 allocator high-water mark。

以红色 256×256 图为例：原生图片加视觉阶段 1.97404 s；权重绑定 10.8749 s；完整 C++ 首 token 78.3018 s；LLM prefill 64.8587 s；decode 0.695921 token/s；采样峰值 11704 MiB。阶段可能重叠，不能盲目相加。可见 LLM prefill 是该次计时中最大已观测阶段，但尚未分解到专家路由、pread、H2D 和 GEMM，因此无法判定最主要内部瓶颈。

专家 cache hit/miss、pread 时间与字节、H2D 时间、cold/warm A/B、cache evictions、GPU allocator high-water、重叠度、两次重放完整 logits 和 A/B/A/B/A/B 尚未测量。没有充分依据选择安全的单项优化，也没有优化前后收益；不得从相近的单次延迟推断优化。
