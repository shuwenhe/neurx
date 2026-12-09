# Qwen3.6 Vision Phase 1.1-C2：独立 Attention 链进度

2026-12-09。**完整 Attention 验收：NOT VERIFIED。** 已运行真实 Layer 0 输出投影与独立链，但尚未满足全部阶段、数值契约和性能观测要求。

## 基线和架构

`main` / `2c8934d74bec41aed751599446b92def081d5322`；保留所有已有未跟踪文件和 makefile 修改。RTX 4060 Ti 16 GiB，driver 580.159.03，NVCC 12.0.140；开始空闲约 14538 MiB。测试使用真实 checkpoint 配置，视觉 depth 27、hidden 1152、16 heads、head dim 72、QKV 3456、spatial patch 16、temporal patch 2、merge 2；Q/K/V 连续布局 `[token,3,head,72]`，视觉为 2D RoPE 和非因果 attention。真实 `blocks.0.attn.proj.weight` BF16 `[1152,1152]`（out,in）和 bias BF16 `[1152]`，由严格 binding shape/dtype 检查。

## 解析 Attention

新增 `test/native-construction/qwen36_vision_1c2_analytical.cu` 直接调用生产合并 kernel：单 token 与四 token，零 Q/K 下手写验证全零 score、均匀注意力/常量 V、最后 token 对第一 token 的非因果贡献、仅单 head 的 V 非零。六项均逐元素匹配，单 token 是底层 kernel 测试，不声明 1×1 视觉网格合法。Dominant score、极端 score、概率和与 BF16 舍入、非零 Q/K 的 head 隔离尚未覆盖。

## 真实投影及独立链

新增 `test/native-construction/qwen36_vision_1c2_full_attention.cu`，基于 C1 参考链，构造两组确定性 Q/K/V，覆盖 2×2、2×4、4×2、4×4、8×8。CPU 从独立原始输入计算 RoPE→attention→AV，然后以 double 累加真实 projection 权重和 bias 后 BF16 舍入；GPU 从同一原始输入经生产 RoPE/attention kernel，将 AV 输入生产 `qwen35_vision_patch_embed` 投影。CPU 后续没有消费 GPU 中间值。额外将 CPU AV 同时交给 CPU/GPU 投影做隔离比较；不是生产 attention 公共接口的整段端到端调用。

两组模式各五个 grid，同输入隔离投影在这些输入上 BF16 结果逐元素一致。全链 64 token 的 max abs / RMSE：模式 1 `0.00390625` / `1.51012e-5`，模式 2 `0.000976562` / `7.87353e-6`；非有限数均 0。模式 1 的投影前 64-token max abs `6.10352e-5`，投影后差异有放大；相对误差近零不宜单独判断。其他网格和相对/平均误差见 `/tmp/neurx_vision_phase1_1c2/run_v2_{normal,pattern2}.log`。未输出 FP32/BF16 ULP 直方图或数学 FP64 全链；CPU 链为 BF16 语义参考，不能冒称完整 FP64 数学链。

代码对投影使用条件性点积界 `gamma_1152*sum(abs(x*w))`、bias FP32 舍入项和相对 BF16 舍入项，并对全链加入 CPU/GPU AV 输入差经权重的绝对值传播；两种模式所有输出无超界。此界依赖 FP32 正常舍入等假设，cuBLAS 归约树未确认，不能视为已证明适用于所有 cuBLAS 实现的严格验收契约，也不替代生产路径 pre-round 观测。RoPE/attention 固定输入局部阈值继承 C1，尚未为所有阶段建立独立理论容差。

## 负对照、Sanitizer 和 gate

原位置、transpose、scale、mask、head 五项负对照保留；新增投影权重 layout 和 bias 错误负对照，均被当前对照检出。注意新增两项是有意扰动 CPU 参考，以证明比较能检测差异，不修改 checkpoint/生产代码。`scripts/run_cuda_sanitizer.py` 对解析程序、完整链测试各运行 memcheck/initcheck，均 `ERROR SUMMARY: 0 errors`；v2 链 pattern2 也运行两项且零错误。其余解析边界和所有输入的安全覆盖尚不完整。

已扩展已有 `make qwen36-vision-attention-acceptance`，编译至 `/tmp/neurx_vision_phase1_1c2/`，执行 C1 五种负对照、解析案例、两模式投影链和两种投影负对照。机器结果 `docs/reports/QWEN36_VISION_PHASE1_1C2_FULL_ATTENTION.json`，此次 gate 脚本返回 2（必要项 NOT VERIFIED）；make 会返回非零，不能把局部结果视为完整 PASS。现有 B5 gate 保留。

## 性能与显存

程序通过 CUDA Event 测量 RoPE、合并 attention kernel，日志含各次值；尚未记录预热后的重复统计、投影/full chain event、跟踪设备分配基线及峰值、实际进程峰值显存。合并 kernel 的 QK/softmax/AV 无法单独测时；没有把全设备空闲量当进程峰值。

## 最终状态与缺口

| 项目 | 状态 / 范围 |
|---|---|
| BF16 RNE | PASS（B5 的 20 个 FP32 案例有限范围） |
| Norm 1 / QKV | NOT VERIFIED；保留 B5 债务 |
| 2D Spatial RoPE | NOT VERIFIED；两固定模式通过局部比较，性质矩阵不足 |
| QK Score / Scaling / Softmax / Attention × V | NOT VERIFIED；少数手写解析案例通过，缺分阶段内部观测和极端情况 |
| Head Concatenation | NOT VERIFIED；单 head V 隔离局部通过，非零 Q/K 串扰未充分覆盖 |
| Output Projection | NOT VERIFIED；真实权重条件性检查通过，FP32 中间、ULP 和契约不全 |
| Independent Full Attention Chain | NOT VERIFIED；两模式五网格已运行，完整独立数学链及必要验收缺失 |
| MLP | NOT STARTED |
| Full Layer 0 | NOT VERIFIED |

剩余主要是 **数值契约和测试基础设施缺口**：测试 trace/生产中间值分离、QK/softmax/AV 独立观测、更多解析与 RoPE 性质、FP64 数学参考、ULP/中点误差、预热 timing 和内存记录。未发现可归因生产缺陷；多图/视频不在本次支持范围。当前未满足本阶段退出条件，不应宣布完整 Attention PASS 或进入以其为已验收基线的 Phase 1.1-D。
