# Patch Merger 独立数值验证

完整验收 **NOT VERIFIED**。在真实 checkpoint 的 6 个 merger tensor 上，独立解析 safetensors raw 与 runtime binding 字节一致、实际生产 CUDA buffer 的 BF16 展开位模式逐元素 mismatch 为 0；tensor 名称、shape、shard、offset、SHA-256 在 `/tmp/neurx_native_multimodal_phase2/merger_raw/manifest.json`。

固定合成输入分别测试 4、8、16、64 个 patch，得到 1、2、4、16 个 2048 维 token。独立 CPU 使用 FP64 点积、阶段 BF16 舍入和精确 erf GELU，GPU 调用生产 merger；四组 max abs 均 `0.0078125`，relative L2 分别为 `0.000990036`、`0.000783018`、`0.000535537`、`0.000566856`，无 NaN/Inf。日志 `merger_gate.log`。8 patch 是 token 数量测试，不能代替 2×4 和 4×2 两个真实图像布局的完整检查。

五项测试专用生产路径故障：错误 patch 组内顺序、在合并后归一化、tanh GELU 替代精确 GELU、FC1 权重转置、丢失 FC2 bias；固定样本正常断言通过，5/5 故障触发预设筛查断言。筛查使用相对 L2 与绝对误差的固定界，只证明这些注入在所测样本可被检测，不是普适 FP32/BF16 理论界。原始每项输出、构建和结果在 `merger_faults/`。

真实 10×22 图片从相同预处理输入出发，独立 CPU 和 GPU 连续运行 patch/position、27 blocks 与 merger，最终 `[55,2048]` max abs 0.10546875、RMSE 0.001178427678、relative L2 0.02831313875、cosine 0.9996148985，NaN/Inf 为 0；CPU 是 FP64 累加/阶段 BF16 近似链，不是精确 cuBLAS 归约。日志 `encoder_cpu_compare.log`。Merger 测试 memcheck/initcheck 均实际执行、零错误。独立 FP64 无阶段舍入链、逐阶段同输入隔离、实际图片其他网格、正式误差契约仍缺；不得把结果标为数值 PASS。
