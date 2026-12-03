# Qwen3.6 并发验收（2026-12-03）

状态 **NOT TESTED**。已构建独立 Runtime 的真实线程并发探针 `test/native-construction/qwen36_concurrency_probe.cu`，计划在长上下文任务结束后分别尝试 1、2、4 个并发请求并报告实际内存准入和退出码。此前 A/B 测试是串行交替，不是并发。每个模型独立加载权重，缺少共享权重调度，当前不能声称 continuous batching，也没有生产并发 API。
