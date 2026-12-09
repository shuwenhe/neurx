# Qwen3.6 Vision Phase 1.1-D：Norm2 / MLP / Residual 进度

2026-12-09。**Independent MLP Chain：NOT VERIFIED。** 已运行真实 Layer 0 权重的 CPU/GPU 独立链和生产 MLP 公共接口；未完成本阶段全部隔离、容差和负对照，不能宣布工程验收通过。

## 基线与架构

开始时 `main`，HEAD `2c8934d74bec41aed751599446b92def081d5322`；保留此前 makefile 修改和所有未跟踪文件。RTX 4060 Ti 16 GiB，driver 580.159.03、NVCC 12.0.140，开始全设备空闲约 14396 MiB。构建和日志位于 `/tmp/neurx_vision_phase1_1d/`；未修改生产 CUDA、模型、S 编译器或旧构建产物。

真实 config 为 depth 27、hidden 1152、intermediate 4304、`gelu_pytorch_tanh`。生产 block：FP32 加 residual 后 BF16 RNE，LayerNorm epsilon `1e-6`，FC1→tanh 近似 GELU→FC2，然后 FP32 加 residual 并 BF16 舍入。生产投影使用 BF16 展开至 FP32、cuBLAS FP32 计算、bias 后 BF16 RNE；GELU 使用 FP32 `tanhf` 并 BF16 RNE。无 PyTorch 计算。

## 真实权重审计

直接解析 safetensors header 的 shape、absolute offset 和 raw BF16 SHA256；线性矩阵为连续 `[out,in]`。`Qwen35VisionBinding::open` 另检查 checkpoint 全部视觉 tensor 的 shape 与 BF16 dtype；本次**没有**单独逐字节比较 binding 与 raw，也没有回读生产设备权重。

| Layer 0 tensor | shape | shard | offset / bytes | raw BF16 SHA256 | 展开 FP32 little-endian SHA256 |
|---|---|---|---|---|---|
| norm2.weight | 1152 | 02 | 562914928 / 2304 | `5bf7d4978d73660052b895dfaa132e8a7892861f6debabe175d2cf54ee5a626a` | `887d7c9a788fdf4424a327c18e5fd6b683422764e8b602df6e6c6d1b12ab0c7d` |
| norm2.bias | 1152 | 02 | 562912624 / 2304 | `15a1efb7193013c3f989b9d6080e0c52f7eb7e7c82dad659418c31f113963e06` | `7aa144d4b3ce976dcb445e2580c88193443035c8451f28c1af8b29699ba03cd5` |
| mlp.linear_fc1.weight | 4304×1152 | 01 | 3835693856 / 9916416 | `26ed55e0f496f6951c50836840828edf3b12a7642de03132277dd61cf7a3e261` | `a17c6420d6c73435e87ff0d962eaf9a23c4704934d83fff5c0819d284e38eba9` |
| mlp.linear_fc1.bias | 4304 | 02 | 562897104 / 8608 | `c88ecf948ffec063f789124182450108b2060d15f04432866c3947479f19c677` | `1927c3e96beb93f87202a9b5dd34be0753b466c7170eff13b824ec0b6163a576` |
| mlp.linear_fc2.weight | 1152×4304 | 01 | 3845610272 / 9916416 | `d5f5b5926f6269b86f0f3f966abdb0e06fe1bfa7ea268280d6b2f7ab4ff71348` | `7a740258a7d9959cb885b60c6136c16249d6e70020058a4cd3665dd190020e41` |
| mlp.linear_fc2.bias | 1152 | 02 | 562905712 / 2304 | `ad3113ab3bf20b525e92257c019da1498252e8ed8f34c12a139a4e7b4a2bce34` | `c3fd870e35faef16b4ef2bc675af6c2f5097fb79ef7b5bc9739f35654d867311` |

Shard 01/02 abbreviate `model-00001-of-00026.safetensors` / `model-00002-of-00026.safetensors`; expanded hashes computed independently from raw bytes, not measured from binding.

## 独立全链和生产接口

`test/native-construction/qwen36_vision_1d_mlp_chain.cu` 独立生成 X 和 attention-like A；CPU、GPU 各自从同一输入出发计算 residual1→Norm2→FC1→GELU→FC2→residual2。GPU 调用生产 `qwen35_vision_layer_norm` 和 `qwen35_vision_mlp` 公共接口；residual 在 host 手工计算，与生产 block 的舍入公式一致，但**没有调用完整 block 生产路径**。CPU 的 FP64 数学链不在中间量化；另一条在每个算子输出 BF16 舍入、但 dot 和 norm 用 FP64 累加，是语义近似，不是精确 FP32 cuBLAS 参考。CPU 不消费 GPU 中间值。4、8、16、64 tokens 各两组固定输入均实际运行；详细 max abs、RMSE、mean abs、relative、非有限计数见机器 JSON 和 `/tmp/neurx_vision_phase1_1d/chain_<tokens>_<seed>.log`。

64 tokens seed 1：Norm2 vs BF16 舍入近似 max abs `9.536743164e-7`；MLP vs 近似 max abs `0.03125`；residual2 vs 近似 max abs `0.0625`、RMSE `0.0003113227126`，均无非有限值。最差 residual index 17120（token 14、channel 992），CPU `-5.5`、GPU `-5.5625`；同一 index 的 MLP 参考 `-5.875`、GPU `-5.90625`。尚未隔离 FC1/GELU/FC2 或追踪中点，因此不能判断这一差异的根因或其是否满足工程契约。相对误差在接近零时可很大，不应单独作为判据。

## GELU 与安全

`test/native-construction/qwen36_vision_1d_gelu.cu` 直接调用生产 GELU kernel，以独立 FP64 tanh 公式和有限输入的 BF16 输出误差近似界检查 16 个 -20 至 +20 固定值；16/16 通过，零及大正/负端解析性质通过。该小集合不覆盖所有中点和真实 FC1 分布，不能作为完整 GELU 验收。残差、Norm2、FC1 和 FC2 尚缺指定的独立隔离和负对照测试。

GELU 和 4-token seed 1 完整链分别实际运行 memcheck、initcheck，四项均 `ERROR SUMMARY: 0 errors`；日志 `/tmp/neurx_vision_phase1_1d/*check.log`。未对所有输入、边界和独立 residual 测试完成 sanitizer。性能事件、预热重复统计和进程显存峰值 **NOT VERIFIED**。

## 自动门禁及状态

新增 `make qwen36-vision-mlp-acceptance`，从源码构建到隔离目录，执行 GELU 固定值断言和八组真实权重链，输出 `QWEN36_VISION_PHASE1_1D_MLP_VALIDATION.json`。脚本在实际失败时返回 1，必要项缺失时返回 2；make 对非零返回失败。当前为 NOT VERIFIED，不将只打印指标的链计为 PASS。未完成七项负对照、FC1/FC2 单算子隔离、误差传播、规范的逐阶段容差和完整性能/安全矩阵。

| 项目 | 状态 |
|---|---|
| Residual 1 | NOT VERIFIED：使用独立输入及 CPU host BF16，但缺边界/生产 block 独立测试 |
| LayerNorm 2 | NOT VERIFIED：局部对照已运行，中间统计和矩阵不足 |
| FC1 / FC2 | NOT VERIFIED：真实权重参与链，未隔离 |
| GELU | PASS（16 个固定输入有限范围）；完整边界 NOT VERIFIED |
| Residual 2 | NOT VERIFIED：链运行，差异未解释 |
| Independent MLP Chain | NOT VERIFIED |
| Production MLP Interface | NOT VERIFIED：调用已完成，数值验收未完成 |
| Full Layer 0 | NOT VERIFIED |

Norm 1、QKV、Attention、Production Device Readback 和完整文本回归继续保留 B5/C3 的 NOT VERIFIED。下一步优先隔离最差元素的 FC1/GELU/FC2 与 BF16 中点，补充残差解析、七个负对照和分阶段数值契约，之后再判定是否可以进入依赖该验收的 Layer 0 联合阶段；本次没有确认生产缺陷。
