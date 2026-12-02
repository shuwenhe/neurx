# S Compiler Phase 1.8 — External Symbol Preservation

**BLOCKED / 未完成**。本轮仅实现外部声明的部分 AST→MIR→SSA 元数据保留，未实现 native 外部调用、重定位或链接。E1/E2 仍为 PARTIAL；未进入 MoE、Layer 0、E3，也未修改模型支持状态。

## 工作区和修改

开始时 S `main` HEAD `9a1619478cd1fe8a3f0f77ee4108b7e42c53a0f1`，既有未跟踪目录 `test/native-external-abi/` 保留；NeurX `main` HEAD `aeef311570c924984e0f81e1be9d1ed2dc601ee6`，既有修改保留。两仓库开始时 `git diff --check` 通过；未提交、切换分支或执行 reset/clean。

本轮 S 生产改动：`src/cmd/compile/internal/mir/program.s`、`ir/program_lower.s`、`ssa/program.s`、`ssa/function_lower.s`。新增测试：`test/function-ssa/external_metadata_test.s`、`test/native-external-abi/signature_metadata_test.s`、`run_signature_metadata.sh`、`run_metadata_lowering.sh`。NeurX 仅新增本报告。

## 数据流及实现

| 阶段 | 状态与证据 |
| --- | --- |
| Parser / AST | 外部声明的原始 `extern_library` 字符串存于 `function_decl`；本轮未重新验证完整 parser→MIR 端到端 |
| Semantic / typed AST | Semantic `function_binding` 保留 `is_external`、原始 `extern_library` 和签名；已有声明契约测试本轮 PASS |
| AST → MIR | 原始首个丢失位置是 `program_signature_with_enums` 构造 `mir_program_function`。本轮解析 `libc:labs` 为 library `libc`、external symbol `labs`、calling convention `c`；无冒号时以 S 声明名作符号，内部函数字段为空。声明校验、其他 ABI 语义和跨所有序列化路径尚未完成 |
| MIR → SSA | MIR 和 SSA 函数结构新增三个字符串字段，`function_ssa_append_function` 将其复制；签名和 external 状态沿原有结构保留。可达 SSA 调用仍按内部 callee 索引表示，并无单独 external call lowering |
| Intrinsic | 已识别 intrinsic 降级为内部函数时清除外部元数据；新增清理后的完整 bootstrap 尚需下方结果确认 |
| AMD64 / ARM64 codegen | **BLOCKED**：两个后端仍拒绝可达 external；未实现外部调用约定或架构重定位 |
| Object / linker / ELF | **NOT TESTED / BLOCKED**：尚未产出含该外部符号的 native 对象；未验证 `readelf`、relocation 或 libc 依赖；当前 native 链接仍为 `ld -nostdlib` |

没有通过关闭语义、借用检查或将未知内部调用视为 libc 符号来绕过错误。

## 本轮测试

| 命令 | 结果 |
| --- | --- |
| `test/native-external-abi/run_signature_metadata.sh` | **PASS**：隔离测试从生产源码提取签名构造函数，以测试替身提供 AST 类型，并将 `std.prelude.char_at` 映射到等价 intrinsic；核对别名、库、调用约定、参数/返回类型与内部函数。不代表真实 Parser→MIR 全链路 PASS |
| `test/native-external-abi/run_metadata_lowering.sh` | **PASS**：隔离执行生产 MIR/SSA 结构与 SSA 追加函数，检查 external library/symbol/约定。先于修改得到 unknown member 红灯；不覆盖每条 clone/序列化路径 |
| `test/native-external-abi/run_libc_labs.sh` | **FAIL**：现有已安装编译器报 `unresolved external function: main.foreign_labs` |
| 本轮首次构建的 native Stage 1 `--compile-unit` 对 `libc_labs.s` | **FAIL**：同样 unresolved；该构建发生在最后加入 intrinsic 清理前，非最终源码完整验证 |
| `bin/s_seed ...libc_labs.s ...` + `bin/s_seed --emit-bin ...` + 运行 | **PASS**：seed C 兼容路径；不是 native libc 支持 |
| `canonical_external_contract_check.sh` | **PASS**：已有 intrinsic 声明及冲突检查，使用已安装编译器 |
| `native_record_borrow_check.sh` | **PASS**：既有限定借用测试 |
| `native_abi_layout_append_check.sh` | **PASS**：内部布局测试，不是 libc ABI |
| NeurX `make qwen35-s-runtime-test` | **PASS**：原有 S 测试子集，不代表安全权重访问 |
| NeurX `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py` | **PASS**：38 项，81.44 s；使用现有已安装编译器 |

## Bootstrap / e1003

本轮首次 `native-bootstrap-no-manifest.sh /tmp/neurx-phase18-bootstrap` 用修改后、最后 intrinsic 清理前的源码生成 native Stage 1，ELF true-selfhost 验证 **PASS**；生成 Stage 2 **FAIL**：`canonical semantic:2698:17: e1003: ambiguous overload`，Stage 3 与自编译 **NOT REACHED**。日志为 `/tmp/neurx-phase18-bootstrap-output.log`。诊断中的行列由 `semantic.s:locate_anchor` 对 anchor 在合并源码中首次文本搜索得到，不一定是实际调用位置；当前命令行诊断没有输出 anchor。候选集合、实际调用类型、与 Seed 差异和最小复现均 **BLOCKED / 未确定**，不能将该行当作根因，也未放宽检查或删除候选。

最终源码重新启动 bootstrap 的结果见下方补充。Linux AMD64 native libc 仍 **FAIL**；Linux ARM64 libc **NOT TESTED**，虽有 qemu-aarch64-static，本机未发现 ARM64 libc sysroot/交叉工具。多参数、指针和不同返回类型的外部 ABI 测试均 **BLOCKED**。

## 未完成事项

真实 parser 到 MIR 的全链路验证；metadata 所有复制/序列化路径与异常声明检查；SSA 外部 call 表示；两架构 C ABI 与重定位；库依赖传递和链接；未知符号诊断；Stage2 e1003 根因及修复；Stage2/3 和 Stage3 自编译；ARM64 libc 执行；最终 NeurX File ABI。上述任何一项未通过都不能宣布 Phase 1.8 完成。

## 工作区并发变化

本轮开始时 NeurX HEAD 为 `aeef311570c924984e0f81e1be9d1ed2dc601ee6`，工作期间观察到 HEAD 被本任务以外的操作变更为 `a000f40268caf3bcfacce5b87ad558a2bc8db550`（`fix:qwen3.6`），原先工作区文件此时已被 Git 跟踪。未由本任务切换、提交或重置；为避免覆盖并发工作，保留观察到的当前状态。本轮 Stage 1–3 的执行发生在观察到变化之前，因此不能将其自动视为新 HEAD 的验证。

## 最终源码补充验证

最终源码（包括 intrinsic 元数据清理）重跑 `/tmp/neurx-phase18-final-bootstrap`：Seed → native Stage 1 **PASS**，Stage 1 → Stage 2 **FAIL**，仍为 `canonical semantic:2698:17: e1003: ambiguous overload`；Stage 3 及自编译 **NOT REACHED**。日志 `/tmp/neurx-phase18-final-bootstrap.log`。

对旧构建源列表按 `canonical_join_sources` 的拼接规则映射，2698:17 为 `amd64_program.s:652` 的字符串 `runtime_env_get` 首次出现，不是实际调用点；编译进度显示正在检查 `compile.internal.syntax.canonical_advance`，其 `canonical_parser.s:82` 含 `runtime_env_get("S_IDENTITY_TRACE", "")`。多个包存在 `extern "intrinsic" func runtime_env_get(string key, string fallback) string` 声明。结合 `locate_anchor` 的首次字符串匹配，这些事实支持同名声明造成歧义的假设，但诊断未列候选，尚未证明具体匹配集合、最小复现或完整根因，故没有声称 e1003 已修复。

观察到 NeurX 新 HEAD `a000f40268caf3bcfacce5b87ad558a2bc8db550` 后，本轮重新执行 `make qwen35-s-runtime-test` **PASS**；重新执行上述 Stage 1–3 pytest **PASS**，38 项、74.20 s。两项仍使用现有安装编译器，不能替代修改后编译器的端到端验证。

新增 `test/native-external-abi/e1003_duplicate_intrinsic.s` 和 `run_e1003_repro.sh`：两个包声明同一签名的 `runtime_env_get`，第三个包调用；本轮编译器实际返回 `e1003: ambiguous overload [anchor=runtime_env_get]`。该最小用例证明同名声明可触发相同诊断，但未证明完整 Stage 2 的候选列表完全相同，也未修复该行为。
