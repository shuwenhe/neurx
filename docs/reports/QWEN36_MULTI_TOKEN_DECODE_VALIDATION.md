# Qwen3.6 多 Token Decode 验证

状态：**NOT TESTED**。更新：2026-12-03T09:45:23+00:00。

GPU 设备显存包含其他进程；2047 输出 2 仅一次 decode，不能代表稳态。数据按各自 PID 和请求时间窗采集。

| 输入 | 输出预算 | 完成 / 全输出 | 状态 | 平均 TTFT 秒 | 平均 TPOT 秒 | 平均 decode token/s | 平均 prefill token/s |
|---:|---:|---:|---|---:|---:|---:|---:|
| 128 | 32 | 0 / 0 | NOT TESTED | — | — | — | — |
| 512 | 32 | 0 / 0 | NOT TESTED | — | — | — | — |
| 1024 | 32 | 0 / 0 | NOT TESTED | — | — | — | — |
| 1900 | 16 | 0 / 0 | NOT TESTED | — | — | — | — |
| 2047 | 2 | 0 / 0 | NOT TESTED | — | — | — | — |

每组三次，具体最小值、中位数、最大值、GPU 利用率、进程显存、CPU RSS 和实际 session 长度见 `decode/summary.json`、`decode/metrics.csv`。若提前 EOS、采样不足、session 长度或缓存配置不符，则不标记该组通过。
