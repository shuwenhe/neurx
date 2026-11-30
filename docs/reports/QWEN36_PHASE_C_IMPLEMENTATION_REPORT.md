
# Qwen3.6-35B-A3B 原生 Hybrid Decoder — Phase C 实施报告

> 范围：**仅 Phase C**（MoE 半层装配 + 完整解码层组装 + 数值验证）。按授权在 Phase C 全绿后停止。
> **未**改 preflight、**未**注册 Qwen3.6 runtime、**未**加载 71.9GB 全模型、**未**做官方 Transformers
> BF16 oracle 标定、**不声称**端到端 token 生成、**不声称**完整 Qwen3.6 支持。
> 本报告只记录**实际构建并在 GPU 上运行验证**的结果，不填造数据。

## 1. 运行标识

| 项 | 值 |
|---|---|
| 起始 Git HEAD | `85324c6a914247ac0ceaf9ebfab4a8574f942681`（Phase A 提交）|
| 最终 Git HEAD | `85324c6a...`（Phase C 7 个新文件当前**未跟踪**；Phase A 先例是属主进程在共享环境中提交，HEAD 可能随后前移）|
| 分支 | `main`（符合约定，未切换）|
| 起始工作区 | 仅 Phase A/B 报告与 Phase B 代码为未跟踪，无其他改动；`git diff --check` 无错误 |
| 破坏性 Git 操作 | 未执行；`/app/shuwen/s` 未修改 |

## 2. Phase C 审计（扩展前）

| 组件 | 现状 | 证据 | Phase C 处置 |
|---|---|---|---|
| `MoESession`（BF16 存储 / FP32 累加）：router→softmax→top-k→renorm + 路由专家(scatter, 懒加载) + 共享专家 | **已实现** | `backend/platform/cuda/hybrid_moe_bf16.{h,cu}` | **复用** |
| MoE 独立 numpy BF16 参考 | **已实现** | `test/native-construction/qwen35_moe_reference.py` | **复用** |
| stage4 MoE 测试 | **在本环境被跳过** | `test_qwen35_stage4_moe.py` 的 `setUpClass` 以 `find_spec('torch')` 门禁，本环境无 torch → **11 skipped** | 本阶段补一条**无需 torch** 的验证 |
| MoESession 在本 GPU 的真实性 | 本阶段**首次实测** | 合成 3 seed：top-8 索引逐一相等，output max_abs 1.5e-5~3.0e-5 vs numpy BF16 参考 | 地基确认 |
| **MoE 半层装配**（post-attn RMSNorm → MoE → residual）| **缺失** | — | **本次新增** |
| **完整解码层**（mixer 半层 + MoE 半层）| **缺失** | — | **本次新增** |
| MoE router/expert GEMM/完整层 之外（完整 40 层栈、BF16 标定、runtime 放行）| 超范围 | — | 后续阶段 |

**关键缺口**：MoESession 是 MoE 核心（如同 Phase A 前的 mixer 会话），但**无 post-attention 归一化、无残差、未与 mixer 半层组装**。Phase C 填补该装配缺口。

## 3. 变更文件（7 个新文件 + 本报告）

| 文件 | 行数 | 说明 |
|---|---|---|
| `backend/platform/cuda/hybrid_moe_layer.h` | 42 | `MoEDecoderLayer` 接口（MoE 半层）|
| `backend/platform/cuda/hybrid_moe_layer.cu` | 124 | post_attn RMSNorm → `MoESession` → residual；复用会话 + 内链 norm/residual |
| `backend/platform/cuda/hybrid_complete_layer.h` | 46 | `CompleteDecoderLayer` 接口（完整解码层）|
| `backend/platform/cuda/hybrid_complete_layer.cu` | 41 | mixer 半层(Phase A) + MoE 半层 的纯组合 |
| `backend/platform/cuda/hybrid_layer_ops.cuh` | 36 | **内链**(匿名命名空间) rms_norm/add_in_place，避免与 `hf_decoder_kernels.cuh`(mixer 半层用)在多 TU 链接时 ODR 冲突；数学与其一致 |
| `test/native-construction/qwen36_phase_c_layer_probe.cu` | 161 | **合成**探针：MoE 半层 + 完整层；experts 经 `expert_loader` 懒加载，不载真实 checkpoint |
| `test/native-construction/test_qwen36_phase_c_layer.py` | 234 | 独立参考(numpy BF16 MoE + Phase A FP32 mixer + rmsnorm + residual)，**无需 torch**；逐中间量验证 |

未改任何现有 Decoder / Runtime 注册 / preflight / 外部编译器；未改 Phase A/B 文件。

## 4. 架构决策

1. **MoE 半层 = 对 `MoESession` 的装配**：`residual=x; h=RMSNorm(x, post_attn_ln); h=MoE(h); out=residual+h`。post-norm 与残差在 **FP32**；MoE 块为 **BF16 存储/FP32 累加**（模型 MLP 的真实精度）。
2. **完整解码层 = mixer 半层(Phase A) + MoE 半层 的纯组合**：`attn = x + mixer(inputLN(x)); out = attn + MoE(postAttnLN(attn))`。无新算子，仅编排两半。
3. **精度边界（诚实界定）**：mixer 半层沿用 Phase A 的 **FP32 正确性基线**，MoE 半层为 **BF16**。完整层因此是**混合精度基线**，用于验证**装配**（归一化位置、两处残差、半层顺序、专家路由），**非**统一精度或官方 BF16 对齐声明。
4. **ODR 规避**：mixer 半层经 `hf_decoder_kernels.cuh`（外链 kernel）做 FP32 RMSNorm；若 MoE 半层也包含同头文件，两 TU 链接会重复定义。故 MoE 半层改用**内链**(匿名命名空间) `hybrid_layer_ops.cuh`，数学一致、符号不冲突，且**不改** Phase A 文件。
5. **专家懒加载**：`MoESession::forward(input, expert_loader)` 仅对被选中的 top-k 专家回调加载权重——为后续 256 专家分页留出接口（本阶段合成少量专家）。

## 5. 集成结果

### MoE 半层（全部 **PASS**）

| 用例 | 配置 | 结果 |
|---|---|---|
| 单 token | hidden16/exp16/top8 | **PASS** |
| 多 token | 5 token | **PASS** |
| 较大配置 | hidden32/exp32/inter16 | **PASS** |
| top_k=1 与 top_k=all | exp8 | **PASS** |
| 热点 router（专家3）| 索引确定性 | **PASS** |

### 完整解码层（全部 **PASS**）

| 用例 | 结果 | 证据 |
|---|---|---|
| DeltaNet + MoE | **PASS** | 6 个中间量(mixer_normed/mixer/attn_output/moe_normed/moe/output)全部达容差 |
| Full Attention + MoE | **PASS** | 同上 |
| decode ≡ prefill | **PASS** | 逐 token decode 与整段 prefill 末态一致（BF16 容差 `atol=1.2e-2`）|
| reset / 非法形状 | **PASS** | reset 后 length 归零重算；错误输入显式报错 |

合计 **9/9 PASS**。

## 6. 数值误差（独立参考，30 个中间量；无 torch）

FP32 张量门禁 `max_abs ≤ 5e-5`、`relative_l2 ≤ 5e-5`；BF16 张量门禁 `max_abs ≤ 1.2e-2`、`relative_l2 ≤ 3e-2`。

| 张量 | 精度 | 次数 | max_abs | max relative_l2 | max mean_abs |
|---|---|---|---|---|---|
| normed（MoE 半层 post-norm）| FP32 | 6 | 1.19e-07 | 3.82e-08 | 1.70e-08 |
| mixer_normed | FP32 | 2 | 2.38e-07 | 6.32e-08 | 3.03e-08 |
| mixer | FP32 | 2 | 1.49e-07 | 1.71e-07 | 2.75e-08 |
| attn_output（mixer 半层输出）| FP32 | 2 | 1.49e-07 | 1.40e-07 | 2.78e-08 |
| moe_normed（post-attn norm）| FP32 | 2 | 3.58e-07 | 1.10e-07 | 6.85e-08 |
| moe（MoE 块输出）| BF16 | 8 | 3.91e-03 | 4.33e-03 | 3.06e-04 |
| output（residual + MoE）| BF16 | 8 | 3.91e-03 | 2.26e-03 | 3.06e-04 |

- FP32 装配部分(归一化/残差/mixer)误差 ≤ 3.6e-7（紧）；BF16 MoE 误差 ≤ 3.9e-3，远低于 BF16 门禁(1.2e-2)。
- MoE 块子算子(router_logits/top_indices/top_weights/first_expert_*/first_shared_*/routed/shared)由 stage4 级 numpy BF16 参考在同一 `MoESession` 上验证（地基 §2：top-8 索引逐一相等）。

## 7. Sanitizer 结果（Phase C 探针，真实执行）

MoE 模式与完整模式各跑 4 工具：

| 工具 | moe 模式 | complete 模式 |
|---|---|---|
| memcheck | **0 errors** | **0 errors** |
| initcheck | **0 errors** | **0 errors** |
| racecheck | **0 hazards** | **0 hazards** |
| synccheck | **0 errors** | **0 errors** |

全部 exit 0。memcheck/initcheck 经 `scripts/run_cuda_sanitizer.py`；racecheck/synccheck 经同 bundle 直接 `compute-sanitizer`。无 BLOCKED。

## 8. TDD / 变异测试（证明非空壳）

- 先写失败测试 → 遇到真实**链接 ODR 冲突**（`hf_decoder_kernels.cuh` 被两 TU 包含）→ 用内链 `hybrid_layer_ops.cuh` 修复 → GREEN。
- **变异**：删除 MoE 半层残差相加 → MoE 半层与完整层的 `output` 用例 **7/9 FAIL**（max_abs≈0.38、relative_l2≈0.31）；decode≡prefill(cuda 自比) 与 reset/error 用例不受影响。恢复后 9/9 复绿。

## 9. 显存（实测，缩维合成）

| 对象 | allocated_bytes（layer 缓冲 + 会话权重/临时）|
|---|---|
| MoE 半层（hidden16/exp16/inter8/shared6）| 2,788 |
| 完整层（full-attn mixer + 上述 MoE）| 5,156 |

真实 256 专家/hidden2048 的 MoESession 显存将显著更大；本阶段为缩维合成（未加载真实权重）。专家懒加载接口已就位，便于后续分页。

## 10. 回归

| 套件 | 结果 |
|---|---|
| Phase A 单层 | **12/12 PASS** |
| Phase B 多层栈 | **12/12 PASS** |
| Phase C（本阶段）| **9/9 PASS** |
| 合计 | **33/33** |

新增 `hybrid_layer_ops.cuh` 未影响 Phase A/B（A+B 24/24 复绿）。

## 11. 已知限制

1. **混合精度基线**：mixer 半层 FP32、MoE 半层 BF16；完整层验证装配正确性，非统一精度。
2. MoE 仅对**自洽 numpy BF16 参考**标定，**未**对官方 Transformers BF16 GPU oracle 标定（需 `torch`）。
3. 两半之间经主机往返传递隐藏态（正确性基线，非融合/常驻优化）。
4. 合成缩维权重与少量专家；**未**加载真实 71.9GB checkpoint，**未**产生真实 token。
5. 完整层尚未并入 Phase B 多层栈（即尚无"完整层 × 40"的栈）。

## 12. 剩余阻塞 / 后续阶段

| 事项 | 恢复条件 | 归属 |
|---|---|---|
| 完整层 × 40 的多层栈 | 将 `CompleteDecoderLayer` 接入 Phase B `HybridDecoderStack` 模式 | Phase D（需授权）|
| 官方 BF16 标定 | `torch==2.6.0+cu124`+CUDA | 后续 |
| 真实 256 专家 + 全模型显存 | 专家分页/offload（懒加载接口已备）| 后续 |
| 端到端 token 生成 / Runtime 放行 | 以上全绿后改 preflight | 后续 |

## 状态图例汇总

```
C MoE 半层装配:           PASS （5/5；post-norm+MoE+residual）
C 完整解码层(mixer+MoE):  PASS （delta+MoE, full+MoE；6 中间量全验证）
C decode ≡ prefill:       PASS
C 独立数值参考(无 torch):  PASS （FP32≤3.6e-7；BF16≤3.9e-3）
C Sanitizer mem/init/race/sync × moe/complete: PASS (0)
C 变异测试:               PASS （删残差 7/9 FAIL → 证非空壳）
A/B 回归:                 PASS （24/24）
官方 BF16 标定 / 完整40层栈 / 全模型 / 端到端: NOT TESTED（超范围，按约束不做）
Overall(Phase C):         PASS —— 交付可运行、可验证的 MoE 半层与完整 Qwen3.5 解码层(mixer+MoE)。
```

## 可复现命令

```bash
cd /app/shuwen/neurx
python3 -m pytest -q test/native-construction/test_qwen36_phase_c_layer.py   # 9/9（无需 torch）
python3 -m pytest -q test/native-construction/test_qwen36_phase_a_layer.py \
                     test/native-construction/test_qwen36_phase_b_stack.py    # 回归 24/24
# sanitizer（对已构建 C 探针，<fixture.json> 见测试 moe_spec/complete）：
python3 scripts/run_cuda_sanitizer.py --tool memcheck  -- artifact/build/qwen36_phase_c/probe < fixture.json
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- artifact/build/qwen36_phase_c/probe < fixture.json
```

> 诚实声明：本阶段在不违反约束（不改 preflight、不注册 runtime、不加载全模型、不做官方 BF16 标定、
> 不声称端到端生成、不动外部编译器、不改 Phase A/B 代码）前提下，交付并**在真实 GPU 上验证**了
> MoE 解码半层与完整 Qwen3.5 解码层(mixer+MoE)：复用既有 `MoESession` 与 Phase A mixer，新增两处
> 归一化/残差装配与独立(无 torch)数值参考；9/9 通过、四类 sanitizer 0 错误、变异测试证明验证有效、
> Phase A/B 回归不破。按"仅 Phase C"停止，等待进入 Phase D（完整层多层栈/端到端方向）的显式授权。
