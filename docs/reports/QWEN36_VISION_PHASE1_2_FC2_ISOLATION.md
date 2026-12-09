# Phase 1.2 — Layer 26 FC2 同输入隔离

在 2×2 seed 1、Layer 26、token 2/channel 514，独立连续 BF16 近似链与实际生产链的 FC2 输出分别为 2096 和 2144，差 48。两种输入分别送入独立 CPU FP64 FC2 和生产 CUDA FC2，**各自全部 4608 个 BF16 输出逐元素一致，最大绝对差均为 0**；GPU 输入重放的全部输出与真实 Block 中捕获的生产 FC2 输出逐元素一致。这是固定样本的同输入结果，不是 FC2 全域验收。

| 指标 | CPU 连续链输入 | 生产 GPU 实际输入 |
|---|---:|---:|
| FP64 dot，不含 bias | 2078.2033982514549 | 2113.7904793324951 |
| FP64 dot 加 bias 23.5 | 2101.7033982514549 | 2137.2904793324951 |
| 顺序 FP32 dot | 2078.20458984375 | 2113.791259765625 |
| 独立 cuBLAS PEDANTIC 1×1 dot | 2078.20336914 | 2113.79052734 |
| 生产 Block 内 GEMM pre-bias | NOT OBSERVED | 2113.79052734375 |
| 生产 FC2 BF16 | 2096（同输入隔离） | 2144（原始 Block） |

生产 post-bias pre-round 在 fused kernel 内，未直接观测；`2137.29052734375` 是生产 pre-bias 加 bias 的测试端推导值。独立 cuBLAS 1×1 的维度/归约可能不同于生产 4×1152 GEMM，不能等同生产内部 trace。

输入传播 `sum(W*(GPU_input-CPU_input)) = 35.587081081040729`，绝对传播和 `sum(abs(W*delta)) = 37.140603444358128`。两侧 FP64 post-bias 到输出的量化偏差分别为 `2096-2101.7033982514549 = -5.7033982514549` 和 `2144-2137.2904793324951 = +6.7095206675049`；它们相差约 12.412918919，和输入传播相加为 48。顺序 FP32 与高精度 dot 的差异在目标点没有改变最终 BF16 档位；相同 bias 下无证据显示 bias 布局错误。此前最终 residual 为 2080 和 2128，差仍为 48；residual 内部本轮没有直接观测。BF16 位模式分别为 `0x4503` 与 `0x4506`，相差 3 个 BF16 间隔；对应局部中点分别为 2104 和 2136。最终 residual 位模式为 `0x4502`、`0x4505`。该分解只针对目标元素。

目标输入及权重的全部 4304 项与差值在 `/tmp/neurx_vision_phase1_2_closure/fc2_target_vector.csv`；完整 4608 元素结果、实际生产 buffer 及归一统计见 `fc2_isolation.log`，独立 cuBLAS 见 `fc2_cublas.log`。Layer 26 的 12 个 tensor 经独立 safetensors payload、binding 逐字节与实际生产设备 BF16 展开逐位核对，mismatch 0；名称、shape、dtype、shard、offset、SHA-256 在 `raw26/manifest.json`。未直接捕获 layer input、Residual1/2 及 fused post-bias pre-round，不能把重放/推导当成生产直接观测。

按前轮完整张量统计计算：Layer 25 B 参考 L2 约 122.867、误差 L2 约 4.066；Layer 26 分别约 4195.306 和 62.265。参考幅度约增 34.1 倍，误差 L2 约增 15.3 倍，因此 relative L2 从约 3.31% 降到 1.48%，而 max abs 增大。误差绝对量并非不变；各 token norm 和完整幅度分位数尚未计算。

真实 FC2 隔离程序分别实际通过 memcheck、initcheck，均退出 0、错误数 0。未确认生产 FC2 算法、权重或 bias 缺陷；其余输入的独立误差界和完整算子验收仍 NOT VERIFIED。
