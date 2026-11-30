# Qwen3.6-35B-A3B 原生端到端推理 — 执行报告

> 目标命令：`make inference CHAT_MODEL_PATH=/home/shuwen/shuwen/model/Qwen3.6-35B-A3B`
> 本报告只记录**实际执行并验证**的结果，不填造数据；无法在本环境完成的部分明确标注 BLOCKED 及恢复条件。

## 1. 运行标识

| 项 | 值 |
|---|---|
| Git HEAD | `ede71cfd0c43946a2b6685b6db1f69d5ea3fdceb` |
| 分支 | `main` |
| 起始工作区 | 干净（0 处未提交改动，未覆盖任何用户修改） |
| 报告时间 (UTC) | 2026-11-30T12:53Z |
| 模型 | `/home/shuwen/shuwen/model/Qwen3.6-35B-A3B`（`model_type=qwen3_5_moe`，26 分片，74 GB） |

## 2. 实际硬件 / 工具链环境（决定性约束）

| 能力 | 本环境实测 | 证据 |
|---|---|---|
| GPU | **无** | `nvidia-smi` → "couldn't communicate with the NVIDIA driver" |
| CUDA 编译器 | **无 `nvcc`** | `nvcc: command not found` |
| PyTorch / Transformers | **无** | `ModuleNotFoundError: torch / transformers` |
| numpy / safetensors / pip | **无**（pip 缺失） | `ModuleNotFoundError`；`pip: command not found` |
| Go / 预编译 S 编译器 | **无** | `go: command not found`；`s`/`s_seed` 不存在 |
| C/C++ 工具链 | 有 | `gcc g++ clang make cmake` 可用 |
| 内存 | 31 GiB（可用 ~24 GiB） | `free -h` |
| 磁盘可用 | ~60 GiB | `df -h` |
| CPU | 12 核 | `nproc` |

**核心结论**：生产级原生推理路径（DeltaNet / 门控注意力 / MoE 的 **CUDA kernel** 计算）无法在本环境编译或运行；官方 BF16 数值 oracle 硬性要求 `torch==2.6.0+cu124` + CUDA（见 `qwen35_official_reference.py::configure_runtime`），也无法运行；完整 BF16 模型 74 GB 远超 24 GiB 可用内存，无法做整模型前向。因此 **Phase B–H（算子计算、完整 Decoder、端到端生成、性能）在本环境外部 BLOCKED**。本次严格不以 mock / 伪造 token / 伪造性能数据绕过。

## 3. 最新模型支持矩阵（基于实测，非历史假设）

状态图例：VERIFIED（有本次测试证据）/ PARTIAL / NOT IMPLEMENTED / FAIL / BLOCKED（外部阻塞）/ NOT RUN（本环境不可运行）。

| 模块 | 实现状态 | 数值验证 | 真实 GPU 验证 | 剩余问题 |
|---|---|---|---|---|
| Config Parser（嵌套 text/vision） | IMPLEMENTED | VERIFIED（Stage1 11/11） | N/A | — |
| Model Manifest（26 分片、693 text 张量） | IMPLEMENTED | VERIFIED（真实分片） | N/A | — |
| Safetensors Loader（mmap/pread） | IMPLEMENTED | VERIFIED（71,903,645,408 B 全量） | N/A | — |
| BF16 Weight Storage | IMPLEMENTED | VERIFIED（字节级 + 有限状态预算） | N/A | — |
| Expert 权重 3D 切片 | IMPLEMENTED | VERIFIED（Stage1 expert slice） | N/A | — |
| RMSNorm / RMSNormGated | REFERENCE（FP64） | VERIFIED（自洽，本次新增） | NOT RUN | CUDA kernel 未在本环境验证 |
| Gated DeltaNet | CUDA kernel 存在 + REFERENCE | VERIFIED（chunk≡recurrent≡增量，本次新增） | NOT RUN | 无 GPU；BF16 对齐未做 |
| Gated Full Attention | CUDA kernel 存在 + REFERENCE | VERIFIED（因果性 + GQA 自洽） | NOT RUN | 无 GPU；BF16 对齐未做 |
| Partial RoPE（文本/标准路径） | REFERENCE | VERIFIED（不变量自洽） | NOT RUN | MRoPE 多模态位置未覆盖 |
| MoE Router / Top-K | CUDA kernel 存在 + REFERENCE | VERIFIED（topk/renorm 自洽） | NOT RUN | 无 GPU |
| Routed Experts | CUDA kernel 存在 + REFERENCE | VERIFIED（scatter≡dense 自洽） | NOT RUN | 无 GPU |
| Shared Expert（含门控） | REFERENCE | VERIFIED（公式自洽） | NOT RUN | 无 GPU |
| DeltaNet Recurrent State / Cache | REFERENCE | VERIFIED（prefix 状态携带≡全量） | NOT RUN | 无 GPU |
| KV Cache（full attention 层） | CUDA 侧存在 | NOT RUN | NOT RUN | 无 GPU |
| Hybrid Decoder Layer（单层装配） | NOT INTEGRATED | NOT RUN | NOT RUN | 无整层组装的可运行路径 |
| Full 40-Layer Decoder | NOT IMPLEMENTED | BLOCKED | BLOCKED | 依赖 GPU + 整模型内存策略 |
| Prefill | NOT IMPLEMENTED | BLOCKED | BLOCKED | 依赖完整 Decoder |
| Incremental Decode（整模型） | NOT IMPLEMENTED | BLOCKED | BLOCKED | 算子级状态携带已自洽验证 |
| LM Head | 权重已加载 | NOT RUN | NOT RUN | 无 GPU |
| Tokenizer（BPE） | IMPLEMENTED（C++） | BLOCKED | N/A | 校验测试需已构建 S 二进制 |
| HTTP Inference | 存在（S/CUDA） | BLOCKED | BLOCKED | 需 S runtime + GPU |

## 4. 本次新增 / 修改文件（全部限定在 `/home/shuwen/shuwen/neurx`）

| 文件 | 类型 | 说明 |
|---|---|---|
| `test/native-construction/qwen35_hybrid_ops_reference.py` | 新增 | 独立 **FP64** 混合算子参考（纯 stdlib，无 numpy/torch/CUDA）。忠实移植官方 `modeling_qwen3_5_moe.py` 的 gated DeltaNet（recurrent+chunk）、门控全注意力、partial RoPE、MoE。**非 NeurX 推理后端**。 |
| `test/native-construction/test_qwen35_hybrid_ops_selfconsistency.py` | 新增 | 自洽测试（`unittest`，无 GPU/torch）。对应 Phase C/D/E 验收语义。 |

未修改任何生产代码、Makefile、preflight、外部 S 编译器或模型权重；未执行破坏性 Git 操作（一个被 Stage1 测试重写的 `artifact/build/qwen35_stage1/mapped-payload.json` 纯基准产物已 `git checkout` 还原）。

## 5. 分阶段验收结果

- **Phase A（配置 + 权重加载）：PASS（本环境实测）**。Stage1 原生 C++ 探针（g++，无 CUDA）对真实模型 11/11 通过；真实 payload 全 26 分片 71.9 GB 逐字节校验通过；preflight 逻辑 4/4 通过。
- **Phase B（BF16 算子）：PARTIAL / 数值语义 VERIFIED（参考级），GPU NOT RUN**。本次提供 FP64 独立参考并自洽验证；原生 CUDA BF16 未运行（无 nvcc/GPU）。
- **Phase C（Gated DeltaNet）：数值自洽 VERIFIED（参考级）**。`chunk ≡ recurrent` 在序列长度 {1,2,3,4,7,8,31,63,64,65,100,128}（跨 chunk 边界）max abs diff < 1e-8；`增量解码（携带状态）≡ 全量 prefill` < 1e-9；非零初始状态下 chunk≡recurrent 通过。**GPU/官方 BF16 对齐：BLOCKED。**
- **Phase D（Gated Full Attention / RoPE）：数值自洽 VERIFIED（参考级）**。因果性（追加未来 token 不改变历史输出 <1e-12）、GQA 分组≡显式重复 <1e-12；partial RoPE：透传维不变、pos0 恒等、成对范数守恒、相对位置点积不变。**GPU：NOT RUN。**
- **Phase E（Qwen MoE）：数值自洽 VERIFIED（参考级）**。router top-k 选择≡按概率排序、权重重归一化和为 1；scatter≡dense expert 路径 <1e-10；shared expert sigmoid 门控公式自洽。**GPU：NOT RUN。**
- **Phase F（完整 Hybrid Decoder）：NOT IMPLEMENTED / BLOCKED**（无整层组装可运行路径；无 GPU；74 GB≫24 GiB）。
- **Phase G（有限显存真实推理）：BLOCKED**（无 GPU）。
- **Phase H（端到端推理）：BLOCKED**（无 GPU、无整模型内存）。

## 6. 实际执行的测试命令

```bash
# 环境与模型预检
python3 scripts/check_inference_model.py /home/shuwen/shuwen/model/Qwen3.6-35B-A3B --json   # exit 1：仍被安全拦截

# Phase A（可运行并通过）
python3 test/native-construction/test_qwen35_stage1.py             # 11/11 OK（自建 g++ C++ 探针 + 真实模型）
python3 test/native-construction/test_qwen35_mapped_payload.py     # OK（真实 26 分片全字节）
python3 test/native-construction/test_inference_model_preflight.py # 4/4 OK

# 本次新增算子参考自洽测试（可运行并通过，无 GPU/torch/numpy）
python3 test/native-construction/test_qwen35_hybrid_ops_selfconsistency.py  # 14/14 OK
```

本环境**不可运行**（证据）：`test_qwen35_stage3.py` 等需 `artifact/build/qwen35_stage3/probe`（CUDA，缺 nvcc/GPU）；`test_tokenizer_validation.py` 需已构建 S 诊断二进制；`test_chat_prompt_format.py` 需 `artifact/build/s_runner/NeurX`（S runtime 未构建）；官方 oracle 需 `torch==2.6.0+cu124`+CUDA。

## 7. 数值误差与参考版本

- 独立参考精度：Python `float`（IEEE-754 **双精度**），`math.fsum` 做归约。
- 自洽阈值（算子级，非对官方 oracle）：DeltaNet chunk≡recurrent 输出/状态 < **1e-8**，增量≡全量 < **1e-9**；注意力因果/GQA < **1e-12**；MoE scatter≡dense < **1e-10**。
- 官方参考来源：仓库内 pinned `artifact/review/qwen35_stage3/source/official/modeling_qwen3_5_moe.py`（逐函数移植 `torch_recurrent_gated_delta_rule`、`torch_chunk_gated_delta_rule`、`apply_rotary_pos_emb`、`Qwen3_5MoeAttention`、`Qwen3_5MoeTopKRouter`、`Qwen3_5MoeExperts`、`Qwen3_5MoeSparseMoeBlock`、`Qwen3_5MoeRMSNormGated`）。
- **重要界定**：本参考仅做**自洽/语义**验证；**尚未**与官方 Transformers BF16 GPU oracle 标定（该标定硬需 torch+CUDA，本环境 BLOCKED）。因此不声称与真实模型 BF16 数值一致。

## 8. 真实 Token IDs 与生成文本

**BLOCKED — 未生成，拒绝伪造。** 真实 token 生成需要完整 40 层 hybrid decoder 在 GPU 上执行（或整模型可容纳的 CPU 路径）。本环境无 GPU、无法容纳 74 GB 权重，故未产生任何 token；按约束不填造数据。恢复条件见第 11 节。

## 9. 性能基准

**NOT RUN / BLOCKED。** 未做 TTFT / TPS / 显存峰值 / cache 命中率等测量——需真实 GPU 推理路径，本环境不具备。唯一可比的真实资源数据来自 Phase A 加载器：单进程校验 26 分片、`verified_bytes=71,903,645,408`、`max_rss` 约 1.0–1.2 GiB（有界 mmap，未物化全部权重）。

## 10. 显存 / 主机内存使用

- GPU 显存：N/A（无 GPU）。
- 主机内存：Phase A 加载器有界 RSS ≈ 1.0–1.2 GiB（证据：`mapped-payload.json`，mmap 只读、不物化）。
- 整模型前向内存需求（BF16 ≈ 67 GiB 权重 + 激活/KV/state）远超 24 GiB 可用 → 本环境不可行。

## 11. 尚未解决的问题 / 外部阻塞与恢复条件

| 阻塞 | 恢复条件 |
|---|---|
| 无 GPU / 无 `nvcc` | 提供带 CUDA 驱动的 NVIDIA GPU 与 CUDA toolkit（`nvcc`、`libcudart`），即可编译并运行 `backend/platform/cuda/*.cu`（DeltaNet/attention/MoE kernel）与 stage2/3/4 探针。 |
| 无官方 BF16 oracle | 安装 pinned `torch==2.6.0+cu124`（+CUDA），即可运行 `qwen35_official_reference.py`，将本 FP64 参考标定到官方 BF16。 |
| 整模型 74 GB ≫ 内存/显存 | 实现 Phase G 的 GPU 权重缓存 + 专家分页 + CPU mmap/NVMe offload（设计见 `docs/QWEN35_MOE_IMPLEMENTATION_GAP.md`），或在 ≥ 足够显存+内存的机器上运行。 |
| S runtime 未构建 | 在具备 Go/C 工具链处 bootstrap S seed 编译器（`s/makefile: bin/s_seed`，纯 gcc）并构建 `artifact/build/s_runner/NeurX`。 |
| 完整 Hybrid Decoder 未集成 | 将已自洽验证的算子按真实 `layer_types`（30 linear + 10 full，`full_attention_interval=4`）组装为 40 层，先单层后多层对齐。 |

## 12. 下一阶段优先级

1. 在 GPU 机器上：用 pinned torch 标定本 FP64 参考 → 冻结各算子 BF16 误差门禁。
2. 编译运行 `backend/platform/cuda` 现有 DeltaNet/attention/MoE kernel，对齐到参考（先 FP32，后 BF16）。
3. 实现 Phase F 单层 → 40 层 hybrid decoder；逐层记录首个数值分歧。
4. 实现 Phase G 有限显存加载（专家分页 + offload），以 B=1、context≤2048 跑真实 prefill/decode。
5. 仅当 Phase A–H 门禁全绿后，才按 `check_inference_model.py` 改造 preflight 放行文本推理。

## 13. 可复现运行命令

```bash
cd /home/shuwen/shuwen/neurx
# 本环境可复现（无需 GPU）：
sudo -A apt-get install -y nlohmann-json3-dev libssl-dev     # Stage1 C++ 探针构建依赖
python3 test/native-construction/test_qwen35_stage1.py                      # Phase A：11/11
python3 test/native-construction/test_qwen35_hybrid_ops_selfconsistency.py  # 算子自洽：14/14
python3 scripts/check_inference_model.py \
  /home/shuwen/shuwen/model/Qwen3.6-35B-A3B                 # 仍 exit 1（安全拦截未解除）
# 需 GPU 环境才能复现（本环境 BLOCKED）：
# make inference CHAT_MODEL_PATH=/home/shuwen/shuwen/model/Qwen3.6-35B-A3B
```

## 最终结论

```
Architecture Support:  PARTIAL   (Phase A 加载/配置/清单 VERIFIED；混合算子语义参考自洽 VERIFIED)
Numerical Correctness: PASS (自洽/参考级)  |  对官方 BF16 oracle: NOT RUN (BLOCKED: 无 torch+CUDA)
Native BF16:           NOT RUN   (BLOCKED: 无 nvcc/GPU)
Full Decoder:          NOT RUN   (NOT IMPLEMENTED / BLOCKED)
Text Inference:        BLOCKED   (无 GPU，74GB≫24GiB，未生成 token，未伪造)
Multi-turn Chat:       NOT RUN   (BLOCKED)
Performance:           NOT RUN   (BLOCKED: 无 GPU)
Vision:                NOT IMPLEMENTED
Video:                 NOT IMPLEMENTED
MTP:                   NOT IMPLEMENTED
Overall:               PARTIAL / BLOCKED  (本环境无法达到端到端 GPU 推理；已在可行范围内取得可验证进展并如实报告阻塞)
```

> 诚实声明：本环境缺少 GPU/CUDA/torch 且内存不足以容纳 74 GB 模型，无法真实完成
> `make inference` 的端到端文本生成。本次在不违反任何约束（不 mock、不伪造、不解除 preflight、
> 不动外部编译器、仅改 neurx）的前提下：确立了真实状态（Phase A 实测通过），补齐了设计文档所缺、
> 且在无 GPU 下唯一可执行的 **独立 FP64 混合算子参考 + 自洽门禁**（Phase C/D/E 语义），
> 为后续在 GPU 机器上的 BF16 标定与完整 Decoder 集成提供可复用、可验证的基座。
