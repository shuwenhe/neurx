# 调度与取消指标

`/metrics` 新增 `neurx_cancelled_requests_total`、`neurx_queue_wait_seconds_count`、`neurx_queue_wait_seconds_sum`、`neurx_queue_wait_seconds_max` 和 `neurx_queue_wait_seconds_average`。已有活跃数、排队数和 token 计数保留。等待统计记录所有返回 acquire 的尝试，包括取消、超时和容量拒绝，并非仅包含成功执行的请求。

请求日志保留队列进入、执行开始、首 token 就绪和结束的单调时间；显式取消额外记录请求 ID、取消登记时间和停止时间。日志整行写入受互斥保护。网络实际 TTFT、独立 prefill/decode 时间和 decode 速率、取消成功/失败独立计数尚未实现或验证，不能将现有值解释为这些指标。

真实模型指标探针：`metrics-r6.txt`。100 轮资源采样：`repeat100-r6-resources.csv`、`repeat100-r6-threads.csv`、`repeat100-r6-summary.txt`。GPU 总显存前段采样混入误启动的独立 TSan 进程，不代表单进程峰值。
