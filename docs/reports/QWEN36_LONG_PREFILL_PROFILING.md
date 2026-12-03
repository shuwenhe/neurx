# Qwen3.6 长 Prefill Profiling

状态：**PARTIAL**。更新：2026-12-03T09:45:23+00:00。

请求起点到 prefill 起点：0.004347 秒（含 tokenizer、准入检查和 reset，无法单独归因 tokenizer）。

同输入同输出预算的未插桩 prefill 1379.540 秒；插桩运行相对变化 +2.22%。两次顺序执行，缓存和外部负载可能不同，不能将差值全部归因于插桩。

1900 token 的插桩 prefill 区间 1410.234 秒。CUDA kernel、复制、API 和 CPU `pread` 的时间可能重叠，不能相加作为总耗时；`pread` 仅记录至少 1 MiB 的调用。

| CUDA kernel 类别 | 设备时间秒 | 次数 |
|---|---:|---:|
| expert_gate_up | 252.7087 | 608000 |
| gated_gqa | 94.3916 | 600 |
| project | 55.0481 | 285000 |
| expert_down_accum | 34.9280 | 608000 |
| shared_gate_up | 32.4168 | 76000 |
| _ZN5neurx4cuda6hybrid7kernels6linearEPKfS4_Pfiiib | 13.1241 | 2400 |
| shared_down | 4.6807 | 76000 |
| recurrent | 2.6817 | 57000 |
| shared_gate_scalar | 1.8545 | 76000 |
| norm_gate | 1.1971 | 57000 |

### copy

- `H2D`：89.9901 秒，286361 次，字段总量 669964163072。
- `D2H`：0.3095 秒，72001 次，字段总量 3580897280。
- `D2D`：0.0011 秒，1200 次，字段总量 77824000。

### pread

- `pread_ge_1MiB`：928.3527 秒，211960 次，字段总量 666768506880。

### api

- `cudaMemcpy_v3020`：242.2178 秒，359562 次，字段总量 0。
- `cudaDeviceSynchronize_v3020`：116.5135 秒，14400 次，字段总量 0。
- `cudaLaunchKernel_v7000`：25.0273 秒，2649003 次，字段总量 0。
- `cudaGetLastError_v3020`：0.0304 秒，70203 次，字段总量 0。
- `cudaGetDevice_v3020`：0.0247 秒，9601 次，字段总量 0。

CPU tokenizer、embedding、RMSNorm、DeltaNet、Attention、router、各 expert 阶段、同步等待等完整独立主机时间尚未全部区分；由上述设备时间不能宣称所有阶段的总体 Top 5。
