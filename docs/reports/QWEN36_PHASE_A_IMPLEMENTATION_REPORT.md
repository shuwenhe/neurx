# Qwen3.6-35B-A3B 原生 Hybrid Decoder — Phase A 实施报告

> 范围：**仅 Phase A**（单层 Hybrid Decoder 装配 + 数值验证）。按授权在 Phase A 全绿后停止，
> 未触及完整 40 层 Decoder、MoE/MLP 半层、Runtime 注册、preflight、以及 71.9GB 全模型加载。
> 本报告只记录**实际构建并在 GPU 上运行验证**的结果，不填造数据。

## 1. 运行标识

| 项 | 值 |
|---|---|
| 原始 Git HEAD | `b6ca9fc86c26777068d2becb920c4ae35a166524` |
| 最终 Git HEAD | `85324c6a914247ac0ceaf9ebfab4a8574f942681`（4 个新代码文件已随 `fix:qwen3.6` 提交，+622 行；本报告文件仍为未跟踪）|
| 分支 | `main`（符合项目约定，未切换）|
| 起始工作区 | 干净（`git status --short` 为空；`git diff --check` 无错误）|
| 代码提交说明 | 共享环境中由仓库属主 `shuwenhe` 提交了本次 4 个代码文件（我未执行提交/破坏性 Git 操作）；工作区内容与提交逐字节一致 |
| 报告时间 (UTC) | 2026-11-30 |
| 目标模型 | `/app/shuwen/model/Qwen3.6-35B-A3B`（`model_type=qwen3_5_moe`）|

破坏性 Git 操作（reset/clean/checkout）：**未执行**。外部 S 编译器仓库 `/app/shuwen/s`：**未修改**。

## 2. 实测硬件 / 工具链（与历史报告环境不同：本环境有 GPU）

| 能力 | 本环境实测 | 证据 |
|---|---|---|
| GPU | **有** NVIDIA RTX 4060 Ti 16GB | `nvidia-smi`，driver 580.159.03 / CUDA 13.0 |
| CUDA 编译器 | **有** `nvcc` 12.0（`-arch=sm_89`）| `nvcc --version` |
| compute-sanitizer | **可用**（repo 注入 bundle）| `scripts/run_cuda_sanitizer.py` 控制套件 4/4 通过 |
| numpy | 1.26.4 | 独立 FP32/FP64 oracle |
| PyTorch / 官方 BF16 oracle | **无** | 官方 BF16 标定 `torch==2.6.0+cu124` → Phase A 不要求（FP32 范围）|
| 内存 / CPU | 31 GiB / 12 核 | `free -h` / `nproc` |

> 说明：历史报告 `QWEN36_35B_A3B_NATIVE_INFERENCE_REPORT.md` 记录的"无 GPU/nvcc"是**上一环境**的约束；
> 本环境具备 GPU + nvcc，因此此前标记 BLOCKED 的 stage2/stage3 原生 GPU 验证**本次已实际运行并通过**。

## 3. 审计结论（现有实现边界）

| 组件 | 现状 | 位置 | Phase A 处置 |
|---|---|---|---|
| Gated DeltaNet 算子核 | 已实现 | `backend/platform/cuda/gated_deltanet_kernels.cuh` | **复用** |
| Gated Full Attention 算子核（含 partial RoPE / GQA / 因果 softmax）| 已实现 | `backend/platform/cuda/gated_attention_kernels.cuh` | **复用** |
| `DeltaNetSession`（FP32，prefill+decode，conv/state）| 已实现 | `hybrid_deltanet_cuda.{h,cu}` | **复用** |
| `FullAttentionSession`（FP32，prefill+decode，KV cache）| 已实现 | `hybrid_attention_cuda.{h,cu}` | **复用** |
| `MixerState` 统一分派（variant + owner 校验 + `kind()`）| 已实现 | `hybrid_mixer_state.h` | **复用** |
| `rms_norm` / `add_in_place` 设备核 | 已实现 | `hf_decoder_kernels.cuh`（`neurx::cuda::kernels`）| **复用** |
| 独立 FP64/FP32 数值 oracle（attention/deltanet）| 已实现 | `test_qwen35_stage2.py` / `test_qwen35_stage3.py` | **复用** |
| **单层装配（input RMSNorm → mixer → residual）** | **缺失（NOT INTEGRATED）** | — | **本次新增** |
| MoE / 完整 40 层 / post-attn norm / MTP / vision | 不在 Phase A | — | **按约束不实现** |

**关键缺口**：mixer 会话刻意假设"输入已归一化"且**不含残差**（见各 `.h` 注释）。因此 Qwen3.5 解码层
"`residual=x; h=inputLN(x); h=mixer(h); out=residual+h`"的 **mixer 半层装配从未被组装成可运行、可数值验证的单元**
——这正是历史报告中 "Hybrid Decoder Layer（单层装配）: NOT INTEGRATED" 的边界。Phase A 填补该缺口。

## 4. 复用的现有算子（无重复实现）

- `neurx::cuda::hybrid::DeltaNetSession` / `FullAttentionSession`（mixer 核心前向，含 QKV 投影、状态更新、门控、输出投影、KV cache）。
- `neurx::cuda::hybrid::MixerState`（DeltaNet/FullAttention 统一分派、owner 归属校验、`kind()`）。
- `neurx::cuda::kernels::rms_norm` / `add_in_place`（输入 RMSNorm 与残差相加）。
- `test_qwen35_stage2.reference` / `test_qwen35_stage3.reference`（mixer 数值 oracle，被 Phase A 测试直接 import 复用）。

## 5. 新增代码（4 个新文件，已随 `85324c6a` 提交）

| 文件 | 行数 | 说明 |
|---|---|---|
| `backend/platform/cuda/hybrid_decoder_layer.h` | 59 | 单层组件接口 `HybridDecoderLayer`（统一 `forward`、`kind`、`reset`、`length`）|
| `backend/platform/cuda/hybrid_decoder_layer.cu` | 160 | 组合 `rms_norm → MixerState.forward → add_in_place`，GPU 执行；复用会话与共享核 |
| `test/native-construction/qwen36_phase_a_layer_probe.cu` | 143 | **合成**探针（不加载真实模型）：按 `layer_types` 构建 delta/full 单层并经**同一** `forward` 驱动 |
| `test/native-construction/test_qwen36_phase_a_layer.py` | 299 | 独立 FP32/FP64 单层 oracle（复用 stage2/3 + 新增 input RMSNorm/残差），逐中间量验证 + 统一分派/错误处理 |

新组件**不触碰**任何现有 Decoder、Runtime 注册或 preflight；探针为纯合成，不加载 71.9GB 权重。

## 6. 实际执行的测试命令与真实结果

```bash
cd /app/shuwen/neurx
# (a) 现有算子基线（历史 BLOCKED，本环境首次实跑）
python3 -m pytest -q test/native-construction/test_qwen35_stage2.py   # Full Attention
python3 -m pytest -q test/native-construction/test_qwen35_stage3.py   # DeltaNet + MixerState 分派
# (b) CUDA sanitizer 控制套件（证明插桩真实有效）
python3 -m pytest -q test/native-construction/test_cuda_sanitizer_p0.py
# (c) 本次 Phase A 单层装配套件（自带 nvcc 构建）
python3 -m pytest -q test/native-construction/test_qwen36_phase_a_layer.py
```

| 套件 | 结果 | 耗时 | 证据 |
|---|---|---|---|
| stage2 Full Attention（含 partial RoPE、KV cache 因果、decode≡prefill、真实 BF16 权重合成输入）| **11/11 PASS** | 27.7s | GPU 实跑 |
| stage3 DeltaNet + MixerState 分派（含 chunk≡decode、真实 BF16 权重、owner/kind）| **16/16 PASS** | 42.1s | GPU 实跑 |
| CUDA sanitizer 控制（干净核 + 故意 OOB/未初始化检出）| **4/4 PASS** | 3.9s | 真实 memcheck/initcheck |
| **Phase A 单层装配（本次新增）** | **12/12 PASS** | 18.3s | GPU 实跑 |

Phase A 12 项（全部 PASS）：
`test_delta_prefill_all_intermediates`、`test_delta_real_head_dimensions`、`test_delta_decode_equals_prefill`、
`test_full_prefill_all_intermediates`、`test_full_real_head_dimensions_partial_rope`、
`test_full_decode_equals_prefill_kv_cache`、`test_full_causal_future_tokens_do_not_change_prefix`、
`test_full_continuous_decode_nonzero_positions`、`test_unified_dispatch_by_layer_types`、
`test_unified_single_entry_handles_both_kinds`、`test_reset_and_invalid_input_rejected`、
`test_residual_is_actually_added`。

### 6.1 TDD / 变异测试（证明测试非空壳）

去掉残差相加（`add_in_place`）后重建探针并复跑：**10/12 FAIL**（`output` max_abs≈1.92、relative_l2≈0.996），
而 `normed`/`mixer`（残差前）仍微误差、FP32-vs-FP64 参考保持一致（≈6.8e-8）——证明套件真实捕获残差/组合错误，
非 mock、非放宽阈值。恢复真实构建后 12/12 复绿。

### 6.2 CUDA Sanitizer（探针，真实执行）

对真实探针跑 3 种输入（delta / full / unified）× 2 工具（memcheck / initcheck）共 6 次：

```
ERROR SUMMARY: 0 errors   ×6   ；exit code = 0
```

## 7. 数值误差（独立 FP32/FP64 oracle，198 个中间量比较）

阈值（冻结，沿用 stage2/3 的 FP32 门禁；**非**官方 BF16 标定）：`max_abs ≤ 2e-5`、`relative_l2 ≤ 5e-5`。

| 中间量 | 比较次数 | max_abs | max relative_l2 | max mean_abs |
|---|---|---|---|---|
| `normed`（input RMSNorm 输出）| 66 | 3.58e-07 | 1.41e-07 | 1.09e-07 |
| `mixer`（mixer 输出，残差前）| 66 | 2.38e-06 | 4.95e-07 | 8.10e-07 |
| `output`（residual + mixer）| 66 | 2.38e-06 | 4.36e-07 | 8.07e-07 |

- 参考自洽：`max(ref_fp32 − ref_fp64) = 7.9e-06`（算子在 FP32 条件良好）。
- mixer **子算子**逐项（`q/k/v/attention` 与 `core/state/history/beta/decay`）由 stage2/stage3 对同一会话验证，均 `≤ 2e-5`；
  本套件验证**装配层**中间量（`normed/mixer/output`）。二者合并满足"逐项比较、不仅验证最终输出"。
- prefill ≡ 逐 token decode：DeltaNet `atol=1e-7`、Full Attention `atol=2e-6` 下 CUDA 自洽（状态/KV cache 携带正确）。

## 8. GPU / 主机内存使用

| 指标 | 值 |
|---|---|
| `HybridDecoderLayer` 自身 GPU 分配（weight+x+normed+out）| 1,200 B（real-head full fixture）/ 700 B（delta fixture）|
| mixer 会话 GPU 分配 | 合成小配置为 KB 级，受 `budget`/`headroom` 准入约束 |
| 进程峰值 RSS | ≈ 104 MiB（Python + CUDA context + nlohmann）|
| GPU 显存 | 16,380 MiB 总；探针占用可忽略（远低于 budget）|

## 9. Phase A 验收对照

| 验收项 | 结果 | 证据 |
|---|---|---|
| DeltaNet 单层 | **PASS** | stage3 16/16 + Phase A delta 用例 |
| Full Attention 单层 | **PASS** | stage2 11/11 + Phase A full 用例 |
| Partial RoPE | **PASS** | stage2 真实头维 + `test_full_real_head_dimensions_partial_rope` |
| KV Cache | **PASS** | stage2 因果 + `test_full_decode_equals_prefill_kv_cache` / 因果前缀不变 |
| Prefill | **PASS** | 两类 mixer 的 prefill 用例 |
| Decode | **PASS** | decode ≡ prefill 等价（两类）|
| Unified Dispatcher | **PASS** | `test_unified_dispatch_by_layer_types`（`dispatch_consistent=True`，kinds=`[linear,full]`）|
| Numerical Reference | **PASS** | 独立 FP32/FP64 numpy oracle，198 比较 ≤ 2.4e-6 |
| CUDA Sanitizer | **PASS** | memcheck+initcheck 6 次 `0 errors`，exit 0 |

**Phase A 全部 PASS，无 BLOCKED。**

## 10. 尚未解决 / 明确超出 Phase A 的事项

| 事项 | 状态 | 原因 |
|---|---|---|
| 官方 Transformers **BF16** oracle 标定 | NOT RUN（超范围）| Phase A 规定"先用 FP32 打通链路"；BF16 标定硬需 `torch+CUDA` |
| post-attention RMSNorm + **MoE/MLP 半层** | NOT IMPLEMENTED（禁止提前做）| Phase B |
| 完整 **40 层** hybrid decoder 装配 | NOT IMPLEMENTED（禁止提前做）| 后续阶段 |
| **MTP** / 视觉 / 视频 / mRoPE 多模态位置 | NOT IMPLEMENTED | 后续阶段 |
| Runtime 注册 / preflight 放行 | 未改（禁止）| 门禁仍拦截 `qwen3_5_moe`，符合预期 |
| 71.9GB 全模型前向 | 未做（禁止）| Phase A 仅合成小张量 |

## 11. 下一阶段（Phase B）建议

1. **BF16 标定**：在具 `torch==2.6.0+cu124` 的 GPU 机上，将本 FP32 单层对齐官方 BF16 oracle，冻结各中间量 BF16 误差门禁；接入已存在的 `hybrid_deltanet_bf16.cu` / `hybrid_moe_bf16.cu`。
2. **装配 MoE 半层**：复用 `qwen35_moe_reference.py` 与 `hybrid_moe_bf16.cu`，实现 `post_attention_layernorm → SparseMoE(router top-8 / 256 experts / shared expert) → residual`，并用独立 oracle 逐项验证（router/topk/scatter≡dense/shared gate）。
3. **完整层 → 多层**：将 mixer 半层与 MoE 半层组合为完整解码层，按真实 `layer_types`（30 linear + 10 full，`full_attention_interval=4`）串成 40 层，逐层记录首个数值分歧。
4. **有限显存**：实现专家分页 + KV/state 预算（16GB 卡无法容纳 BF16 全模型），以 B=1、context≤2048 跑真实 prefill/decode。
5. 仅当 Phase A–H 全绿后，才按 `scripts/check_inference_model.py` 改造 preflight 放行文本推理。

## 可复现命令

```bash
cd /app/shuwen/neurx
python3 -m pytest -q test/native-construction/test_qwen36_phase_a_layer.py          # 12/12
# sanitizer（对已构建探针）：
python3 scripts/run_cuda_sanitizer.py --tool memcheck  -- artifact/build/qwen36_phase_a/probe < <fixture.json>
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- artifact/build/qwen36_phase_a/probe < <fixture.json>
```

## 最终结论

```
Audit:                 DONE     （缺口 = 单层装配 input-norm/residual；算子/会话/分派/oracle 均已存在）
DeltaNet 单层:          PASS     （GPU 实跑，逐中间量 ≤ 2.4e-6）
Full Attention 单层:    PASS     （GPU 实跑，partial RoPE + KV cache 因果）
Unified Dispatcher:    PASS     （同一 forward 经 MixerKind 驱动两类，dispatch_consistent=True）
Prefill / Decode:      PASS     （decode ≡ prefill 自洽）
Numerical Reference:   PASS     （独立 FP32/FP64 oracle，非 mock；变异测试证明非空壳）
CUDA Sanitizer:        PASS     （memcheck + initcheck，0 errors）
Native BF16:           OUT-OF-SCOPE（Phase A 为 FP32；BF16 标定留待 Phase B）
MoE / 完整 Decoder:     NOT DONE（按授权禁止提前实现）
Overall(Phase A):      PASS —— 交付真实可运行的单层 DeltaNet 与 Full Attention，并证明二者经统一接口执行。
```

> 诚实声明：本次在不违反约束（不 mock、不伪造、不放宽阈值、不解除 preflight、不动外部编译器、
> 不加载全模型、不提前做 MoE/完整 Decoder/Runtime 注册）的前提下，完成并**在真实 GPU 上验证**了
> Phase A 单层 Hybrid Decoder 装配：复用既有算子/会话/分派，新增 input RMSNorm + 残差的组合层与
> 独立数值 oracle，12/12 通过、sanitizer 0 错误、变异测试证明验证有效。按"仅 Phase A"要求就此停止，等待进一步授权。
