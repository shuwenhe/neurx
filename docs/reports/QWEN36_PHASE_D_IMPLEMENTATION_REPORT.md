
# Qwen3.6-35B-A3B 原生 Hybrid Decoder — Phase D 实施报告

> 范围：**仅 Phase D**（完整解码层的多层栈：mixer 半层 + MoE 半层，逐层堆叠）。按授权在 Phase D 全绿后停止。
> **未**改 preflight、**未**注册 runtime、**未**加载 71.9GB 全模型、**未**做官方 BF16 oracle 标定、
> **未**实现 embedding/LM head/最终归一化（即不产生 logits）、**不声称**端到端 token 生成、**不声称**完整 Qwen3.6 支持。
> 本报告只记录**实际构建并在 GPU 上运行验证**的结果，不填造数据。

## 1. 运行标识

| 项 | 值 |
|---|---|
| 起始 Git HEAD | `85324c6a914247ac0ceaf9ebfab4a8574f942681`（Phase A 提交）|
| 最终 Git HEAD | `85324c6a...`（Phase D 4 个新文件当前**未跟踪**；Phase A 先例为属主进程在共享环境提交，HEAD 可能随后前移）|
| 分支 | `main`（未切换）|
| 起始工作区 | 仅 Phase A/B/C 报告与 Phase B/C 代码为未跟踪；`git diff --check` 无错误 |
| 破坏性 Git 操作 | 未执行；`/app/shuwen/s` 未修改；未改 Phase A/B/C 代码 |

## 2. 审计（扩展前）

| 组件 | 现状 | 本阶段处置 |
|---|---|---|
| `CompleteDecoderLayer`（Phase C：mixer 半层 + MoE 半层）| 已实现+验证（9/9）| **复用，作为栈元素** |
| `HybridDecoderStack`（Phase B：mixer 半层的多层编排）| 已实现+验证（12/12）| **复用其编排范式**（共享 position、lockstep、去同步检测）|
| `MoESession` / Phase A mixer 会话 | 已实现 | 经上述两层间接复用 |
| **完整层的多层栈**（完整层 × N，每层含独立 MoE + 独立专家）| **缺失** | **本次新增** |

**关键缺口**：Phase B 栈堆叠的是 mixer 半层；Phase C 造出完整层但仅单层。二者之间"完整层 × N 的可运行、可验证栈"从未存在——Phase D 填补。

## 3. 变更文件（4 个新文件 + 本报告）

| 文件 | 行数 | 说明 |
|---|---|---|
| `backend/platform/cuda/hybrid_complete_stack.h` | 47 | `CompleteDecoderStack` 接口 |
| `backend/platform/cuda/hybrid_complete_stack.cu` | 85 | 顺序编排完整层：隐藏态逐层传播、共享 position、lockstep、去同步检测；每层带**自己的专家 loader** |
| `test/native-construction/qwen36_phase_d_stack_probe.cu` | 210 | **合成**探针：组装完整层栈，prefill/decode/reset + 双栈隔离 + 计时 + 显存探测；experts 懒加载，不载真实 checkpoint |
| `test/native-construction/test_qwen36_phase_d_stack.py` | 257 | 独立参考（无 torch）：**逐层 stage-wise** 验证为主 + 浅栈端到端链；复用 Phase A/C 参考 |

未改任何现有 Decoder / Runtime 注册 / preflight / 外部编译器 / Phase A/B/C 文件。

## 4. 架构决策

1. **栈 = 对 Phase C 完整层的编排**，复用 Phase B 范式：`run_chunk` 顺序调用各完整层 `forward`，上一层 `output` 作下一层输入；chunk 前后校验所有层在同一长度（去同步检测）。
2. **每层独立状态 + 独立专家**：每个 `CompleteDecoderLayer` 自带 mixer 会话（KV cache/recurrent state）+ MoE 会话 + **本层专家 loader**；栈持 `vector<loader>`（一层一个）。层间、栈间均不共享可变状态。
3. **验证策略（针对 BF16 + 离散路由的关键设计）**：MoE BF16 舍入会跨层累积，且 router top-k 离散，端到端朴素比对会在深栈放大。故**主门禁用逐层 stage-wise**：取探针每层真实输出，用**上一层的 GPU 实际输出**作下一层参考输入，逐层与独立 Phase C 完整层参考比对——每层 router 看到与参考相同的输入，top-k 稳定、误差不跨层放大。另对浅栈（2 层）做**完整独立端到端链**交叉校验。
4. **精度**：沿用混合基线——mixer 半层 FP32、MoE 半层 BF16/FP32 累加。栈验证**装配与逐层正确性**，非统一精度或官方对齐声明。

## 5. 分层集成结果（全部 **PASS**）

| 用例 | 配置 | 结果 |
|---|---|---|
| D1 | 1 完整层 | **PASS** |
| D2 | 2 混合完整层 + 端到端交叉校验 | **PASS** |
| D4 | 4 混合完整层 | **PASS** |
| D8 | 8 混合完整层 | **PASS** |
| D40 | **40 层真实顺序** | **PASS**（`config.json`：30 linear+10 full；`kinds==layer_types` 逐一相符；**每个配置层都执行**；合成缩维、未载真实权重）|

合计 **10/10 PASS**（含 decode≡prefill、隔离、reset、错误、显存）。

## 6. 状态隔离（**PASS**）

| 用例 | 结果 | 证据 |
|---|---|---|
| 两栈互不共享 | **PASS** | 交错运行时 B 的 prefill 与 B 单独运行**逐位相等**（`assert_array_equal`）|
| reset A 不影响 B | **PASS** | reset A 后 B 仍能在 position=3 decode，无错误 |
| reset 恢复独立状态 | **PASS** | reset 后重跑同输入，输出逐位相等 |
| 非法形状 / 超 context | **PASS** | 显式 error |

## 7. 数值误差（逐层 stage-wise，独立参考，无 torch，55 次逐层比较）

BF16 门禁：`max_abs ≤ 1.2e-2`、`relative_l2 ≤ 3e-2`。

| 深度 | 层数 | max_abs | max relative_l2 | max mean_abs |
|---|---|---|---|---|
| 1 | 1 | 9.77e-04 | 4.13e-04 | 5.83e-05 |
| 2 | 2 | 9.77e-04 | 6.92e-04 | 8.46e-05 |
| 4 | 4 | 9.77e-04 | 7.07e-04 | 8.18e-05 |
| 8 | 8 | 1.95e-03 | 1.41e-03 | 2.01e-04 |
| 40 | 40 | 1.95e-03 | **9.94e-04** | 2.47e-04 |

- **40 层每层** max_abs ≤ 1.95e-3、relative_l2 ≤ 1.0e-3——远低于 BF16 门禁，证明 40 个完整层逐一正确。
- 浅栈（2 层）端到端独立链交叉校验通过（`atol=1.6e-2`）。
- decode ≡ prefill（cuda 自洽）：`atol=1.5e-2` 通过。

## 8. Sanitizer（Phase D 探针，8 层完整栈，prefill+decode+reset）

| 工具 | 结果 | exit |
|---|---|---|
| memcheck | **0 errors** | 0 |
| initcheck | **0 errors** | 0 |
| racecheck | **0 hazards** | 0 |
| synccheck | **0 errors** | 0 |

memcheck/initcheck 经 `scripts/run_cuda_sanitizer.py`；racecheck/synccheck 经同 bundle 直接调用。无 BLOCKED。

## 9. TDD / 变异测试（证明非空壳）

- 先写失败测试 → GREEN。
- **变异**：把"每层输入=上一层输出"改为"每层输入=栈输入"（破坏顺序传播）→ 多层用例 D2/D4/D8/D40 **FAIL**（layer 1 起 relative_l2≈0.91）；单层 D1 与 cuda 自洽（decode≡prefill/隔离/reset）用例不受影响。恢复后 10/10 复绿。

## 10. 显存与性能（实测，缩维合成；**非真实模型**）

| 深度 | 逐层缓冲+会话字节 | GPU build delta（粗，2MiB 量化）| prefill (ms) |
|---|---|---|---|
| 1 | 5,156 | 2,097,152 | 2.30 |
| 2 | 10,312 | 2,097,152 | 2.53 |
| 4 | 20,624 | 2,097,152 | 2.97 |
| 8 | 41,248 | 2,097,152 | 6.24 |
| **40** | **206,240** | 2,097,152 | **22.21**（3 token）/ decode **12.44**（1 token）|

- `allocated` = 深度 × 5,156，**严格线性**；GPU 空闲 delta 因 2MiB 粒度对 KB 级合成层不可分辨（仅单调断言）。
- 时延随深度上升（每层 mixer+MoE 各有主机往返；MoE 逐 token 逐专家循环），为**正确性基线**而非优化路径。40 层数字为缩维合成**实测**（16 专家/hidden16，**非**真实 256 专家/hidden2048、非外推）。

## 11. 回归

| 套件 | 结果 |
|---|---|
| Phase A 单层 | 12/12 |
| Phase B mixer 多层栈 | 12/12 |
| Phase C 完整单层 | 9/9 |
| **Phase D 完整层多层栈** | **10/10** |
| 合计 | **43/43** |

## 12. 已知限制

1. **混合精度基线**：mixer FP32 / MoE BF16；栈验证装配与逐层正确性，非统一精度。
2. 栈为**解码器主体**（40 层 mixer+MoE）；**无** token embedding、**无**最终 RMSNorm、**无** LM head（即不产生 logits），尚非到 logits 的完整前向。
3. 两半/各层经主机往返传隐藏态（正确性基线，非融合/常驻优化）。
4. 合成缩维 + 每层 16 专家；**未**载真实 71.9GB、**未** 256 专家、**未**产生真实 token。
5. 深栈端到端朴素比对受 BF16 跨层累积 + 离散 top-k 限制；故主门禁用逐层 stage-wise（已说明、已实测）。

## 13. 剩余阻塞 / 后续阶段

| 事项 | 恢复条件 | 归属 |
|---|---|---|
| embedding + 最终 norm + LM head（到 logits 的完整前向）| 复用现有 embedding/norm/LM-head kernel 装配并以独立参考验证 | Phase E（需授权）|
| 官方 BF16 标定 | `torch==2.6.0+cu124`+CUDA | 后续 |
| 真实 256 专家 + 全模型显存 | 专家分页/offload（懒加载接口已备）| 后续 |
| 端到端 token 生成 / Runtime 放行 | 以上全绿后改 preflight | 后续 |

## 状态图例汇总

```
D 完整层多层栈编排:        PASS
D 渐进 1/2/4/8/40:        PASS （40 层真实顺序；每层皆执行）
D 逐层 stage-wise 数值:   PASS （max_abs ≤ 1.95e-3；relative_l2 ≤ 1.4e-3）
D 浅栈端到端独立链:        PASS
D decode ≡ prefill:       PASS
D 状态隔离 / reset:        PASS （逐位相等）
D Sanitizer mem/init/race/sync: PASS (0)
D 变异测试:               PASS （破坏链式 → 多层 FAIL）
A/B/C 回归:               PASS （33/33）
embedding/LM head/到logits / 官方BF16 / 全模型 / 端到端: NOT TESTED（超范围）
Overall(Phase D):         PASS —— 交付可运行、可验证的完整 Qwen3.5 解码器主体(40 层 mixer+MoE)。
```

## 可复现命令

```bash
cd /app/shuwen/neurx
python3 -m pytest -q test/native-construction/test_qwen36_phase_d_stack.py     # 10/10（无需 torch）
python3 -m pytest -q test/native-construction/test_qwen36_phase_a_layer.py \
  test/native-construction/test_qwen36_phase_b_stack.py \
  test/native-construction/test_qwen36_phase_c_layer.py                        # 回归 33/33
```

> 诚实声明：本阶段在不违反约束（不改 preflight、不注册 runtime、不载全模型、不做官方 BF16 标定、
> 不实现 LM head/embedding/到 logits、不声称端到端生成、不动外部编译器、不改 Phase A/B/C 代码）前提下，
> 交付并**在真实 GPU 上验证**了**完整 Qwen3.5 解码器主体**——40 层(mixer+MoE)混合栈：复用 Phase C
> 完整层与 Phase B 编排，新增完整层多层栈 + 逐层独立数值参考（无 torch）；10/10 通过、四类 sanitizer
> 0 错误、变异测试证明验证有效、A/B/C 回归不破（43/43）。按"仅 Phase D"停止，等待进入 Phase E
> （embedding + LM head + 到 logits 完整前向）的显式授权。
