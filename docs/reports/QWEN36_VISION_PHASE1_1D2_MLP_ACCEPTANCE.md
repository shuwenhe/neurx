# Qwen3.6 Vision Phase 1.1-D2：MLP 误差追踪与验收进度

2026-12-09。**MLP 有限范围工程验收：NOT VERIFIED。** 已解释 64-token seed 1 最终 residual 的 BF16 舍入机制；尚未完成生产投影 pre-round 观测和所有算子验收，不能把条件性解释当作全部误差的唯一根因。

## 基线与环境

开始时 `main` / `2c8934d74bec41aed751599446b92def081d5322`，保留 makefile 修改和所有已有未跟踪文件。RTX 4060 Ti 16 GiB、driver 580.159.03、NVCC 12.0.140，初始全设备空闲约 14569 MiB。新产物位于 `/tmp/neurx_vision_phase1_1d2/`；未修改生产 CUDA、checkpoint 或 S 编译器，未覆盖已有产物或创建 commit。

## 最差元素与 residual 舍入

真实权重、独立 X/A 和 D1 的 BF16 舍入/FP64 累加近似参考。trace 使用生产 Norm/FC1/FC2 投影和直接启动生产 GELU kernel，手动编排结果与生产 MLP 公共接口逐元素一致；它不是生产 MLP 内部寄存器观测。16 token seed 1 的最差位置同为 token 14/channel 992；64 token seed 2 最差是 token 24/channel 68，最终 max abs `0.0625`。

64 token seed 1 最差 index 17120（token 14/channel 992）：X `0.31640625`，A `0.04296875`，共同 residual1 `0.359375`。CPU MLP `-5.875`（BF16 `0xc0bc`），GPU MLP `-5.90625`（`0xc0bd`），相差 1 个 BF16 间隔。加法在 FP32 得 `-5.515625`（`0xc0b08000`）和 `-5.546875`（`0xc0b18000`），分别恰是相邻 BF16 的中点；ties-to-even 分别得到 `-5.5`（`0xc0b0`）与 `-5.5625`（`0xc0b2`），差 0.0625、2 个该量级的 BF16 间隔。手写预期 residual 测试的正负中点、零、抵消、近零和不同量级等 8 项均通过。它是独立 host 测试，不是生产 block residual 的直接观测。

目标 FC2 的 CPU/GPU 各自 GELU 输入经过独立 FP64 点积加 bias 分别为 `-5.89062478767181` 和 `-5.8906360393505`；BF16 `-5.875`/`-5.90625` 的中点为 `-5.890625`。同一元素的有符号输入传播 `sum(w*delta_x)=-1.12516786881553e-5`，绝对和 `1.25347955277758e-5`，因此在 FP64 诊断中上游 GELU 输入差跨越该中点。生产 FC2 实际 FP32 pre-round 未读取，不能宣称已将 GPU 规约和 bias 舍入的贡献完全分解。

16 token seed 1 的 GPU 输入 FP64 点积 `-5.89062499852137` 在中点上方约 `1.48e-9`，但 GPU BF16 为下侧；生产 FP32 规约/舍入对这一更敏感案例的具体作用尚未测到。64 token seed 2 目标 CPU/GPU 输入 FP64 点积 `8.84366677909236` / `8.8441742339212`，有符号传播 `0.000507454828840045`，绝对和 `0.000507666933386521`；详细十进制和位模式见相应日志。CPU 的 BF16 语义链使用 double dot 累加，不等于精确 cuBLAS FP32 顺序。

## 同输入隔离

CPU Norm 或 GPU Norm 的 BF16 输出分别作为 FC1 的共同输入；CPU FC1 或 GPU FC1 输出分别作为 GELU 共同输入；CPU GELU 或 GPU GELU 输出分别作为 FC2 共同输入。CPU 使用 double 累加/算式后 BF16 舍入，GPU 调用生产投影和 GELU kernel。以下为 64 token seed 1 的最大绝对差（完整 16/64 token seed 1、64 token seed 2 日志分别为 `trace_v2_16_1.log`、`trace_v2_64_1.log`、`trace_v2_64_2.log`）：

| 隔离输入 | FC1 / GELU / FC2 max abs |
|---|---:|
| CPU Norm → FC1 | 0.0078125 |
| GPU Norm → FC1 | 0.0078125 |
| CPU FC1 → GELU | 0.00001525878906 |
| GPU FC1 → GELU | 0.00001525878906 |
| CPU GELU → FC2 | 0.0078125 |
| GPU GELU → FC2 | 0.00390625 |

这些结果显示同输入下仍存在数值差异，但 FP64 与 FP32 的规约、`tanh` 与 `tanhf`、BF16 中点均可能参与；尚未输出生产 pre-bias/pre-round、FP32 ULP 分布或完成条件性界验证，不能断定 FC1、GELU、FC2 存在生产异常，也不能宣称其已经通过验收。逐阶段替换的完整 counterfactual 表未实现。

## 权重与负对照

独立解析 safetensors header、读取 raw BF16 并计算 SHA256，与 `Qwen35VisionBinding` 读取的六个 Norm2/FC1/FC2 tensor 的 SHA256 和字节数一致；shape/offset 见 `/tmp/neurx_vision_phase1_1d2/binding.log` 及 D1 报告。SHA256 相同是完整字节内容的强校验，不是逐字节比较或生产设备缓冲直接回读；后者仍 NOT VERIFIED。

七项 CPU 参考侧实际扰动——错误 epsilon、FC1 layout/bias、ReLU 替代 GELU、FC2 layout/bias、缺失 residual——分别运行并以与无扰动参考逐元素不一致返回 1，检测到的数量依次为 1151、1147、1151、1143、1150、1152、763。它们证明 CPU 检测器对这些突变有响应，不证明生产路径独立比较或完整门禁覆盖。

## Sanitizer、性能和门禁

新 `trace_v2` 对 64 token seed 1 和 2 分别实际执行 memcheck、initcheck，四份日志均 `ERROR SUMMARY: 0 errors`；覆盖实际生产 Norm、FC1、GELU kernel、FC2 和 MLP 公共入口，以及测试编排，host residual 无 CUDA kernel。未覆盖所有边界、完整参考突变与生产 block。性能预热 3 次/测量 10 次、分阶段 latency、device tracked peak 和进程显存采样均 NOT VERIFIED；性能不足不会被标为数值 FAIL。

扩展已有 `make qwen36-vision-mlp-acceptance`，自动执行原 D1 诊断、8 项手写 residual、七种 CPU 错误注入和三组同输入 trace；机器结果为 `docs/reports/QWEN36_VISION_PHASE1_1D2_MLP_ACCEPTANCE.json`。当前脚本正确返回 2（必要项 NOT VERIFIED），实际失败返回 1；make 对非零目标返回非零。日志保存在 `/tmp/neurx_vision_phase1_1d2/`。B5 和 C3 门禁未弱化。

## 结论与研发推进

- `0.0625` 的 residual2 差异在目标样本中由输入 MLP 的一个 BF16 间隔，经过两个恰落中点的 FP32 加法及各自 ties-to-even 产生两个间隔；64-token seed 1 的 FP64 点积上游输入传播跨过 FC2 中点，但生产 FP32 pre-round 未观测。
- FC1、GELU、FC2 均有同输入比较，但精确 FP32/独立 cuBLAS pre-round、条件性阈值、GPU 内部 trace 和全量阶段归因缺失，**三者分别 NOT VERIFIED**，未确认生产缺陷。
- 七项 CPU 侧扰动均检出；生产路径完整负对照 **NOT VERIFIED**。
- 生产 MLP 公共接口已调用且与测试编排一致，完整有限范围数值验收 **NOT VERIFIED**；生产 block residual 未直接调用。
- 可按本阶段研发指令在保留这些未验收债务的前提下开展 Full Layer 0 集成测试；不得宣布 MLP 或 Full Layer 0 PASS。性能和设备 readback 的缺口应继续明确区分为测试基础设施缺口。
