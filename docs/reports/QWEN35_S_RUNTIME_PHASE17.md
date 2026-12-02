# Qwen3.6 S Native ABI Phase 1.7

**BLOCKED / 未完成。** 本轮没有实现 native 外部 ABI，也没有将不完整 ABI 接入 NeurX。E1/E2 继续 PARTIAL；没有进入 MoE、Layer 0 或 E3。

## 工作区和修改

开始时 S `main` / `9a1619478cd1fe8a3f0f77ee4108b7e42c53a0f1`，工作区干净；NeurX `main` / `aeef311570c924984e0f81e1be9d1ed2dc601ee6`，已有修改见 git status。两仓库开始时 `git diff --check` 通过。本轮未切换分支或提交；未修改 compiler 生产代码及 NeurX 现有文件。新增 S `test/native-external-abi/libc_labs.s`、`run_libc_labs.sh` 和 NeurX 本报告。未修改模型支持状态或预检。

## 根因与编译链

- Parser：`canonical_parser.s:1114` 接受 `extern` 并将字符串放到 `function_decl.extern_library`；已有外部契约测试通过。
- Semantic：`semantic.s:1167` 记录 `is_external`、`extern_library`；重复声明签名/库冲突测试通过。未证明任意 libc 参数和类型 ABI 正确。
- MIR：`ir/program_lower.s:111-130` 把带包名的 S 函数名放进 `symbol`，仅把无函数体标成 `external`；`mir_program_function` 没有外部库或目标符号字段，因此 `libc:labs` 丢失。签名和可达调用仍在 MIR 表达。
- SSA：`ssa/function_lower.s:38-52` 只复制 S symbol、参数类型、结果和 block，函数结构没有外部库/符号，无法正确识别真实动态符号。
- Codegen：AMD64 `codegen/amd64_program.s:383` 与 ARM64 `codegen/arm64_program.s:336` 对仍可达外部声明显式报 unresolved；常规调用只按 S 内部函数索引发出调用。`__syscall0` 只有声明，没有被列入 `mir_native_intrinsic_result` 支持列表，故保留外部状态后遭同样拒绝。现有 intrinsic 白名单可正常使用，不能外推到任意系统调用。
- Linker/runtime：`core/native_build.s:185-190` 用 `ld -nostdlib` 链接一个对象，没有 libc、动态加载器或外部库映射；由于 codegen 先拒绝，libc 链接和运行时解析未执行。S 的 string/array 是 S 内部布局，不能直接假设为 C 指针；引用参数也受 MIR 所有权验证约束。不能通过去掉拒绝或只加 `-lc` 达到安全 ABI。

要完成需要贯穿 AST→MIR→SSA 保留经验证的 library/target/调用约定，对支持的 C ABI 类型、指针生命周期、整数宽度和结构布局设定明确契约，按架构生成调用，再实现受控链接并验证错误与未知符号。外部符号不得与内部 S 名字混淆；新增的 `labs` 测试故意用不同 S 名称和 libc 名称。

## 本轮测试

| 项目及命令 | 结果 |
| --- | --- |
| `test/native-external-abi/run_libc_labs.sh` | **FAIL**：`unresolved external function: main.foreign_labs`；尚未进入 libc 链接或执行 |
| NeurX `test/native-construction/run_qwen35_file_abi_capability.sh` | **FAIL**：文件 extern 和 `__syscall0` 均 unresolved |
| `test/native-bootstrap-diagnostic/canonical_external_contract_check.sh` | **PASS**：已知 intrinsic 声明、冲突验证；不代表 libc ABI |
| `test/native-bootstrap-diagnostic/native_abi_layout_append_check.sh` | **PASS**：已有内部布局测试；不代表 C 结构体 ABI |
| `test/native-bootstrap-diagnostic/native_record_borrow_check.sh` | **PASS**：既有受限借用测试 |
| `test/native-bootstrap-diagnostic/canonical_external_reachability_check.sh` | **FAIL**：seed 编译 `mir/program.s:1051` 时 `use of undeclared symbol 'std'` |
| `test/native-bootstrap-diagnostic/canonical_borrow_production_check.sh` | **FAIL**：`unproven native borrow control flow in amd64_emit_native_intrinsic ... IR record 71552` |
| `test/native-bootstrap-diagnostic/extern_decl_check.sh` | **FAIL**：`ast.s:356:56`，`dump_var` 参数 `var_decl` 类型不匹配 |
| NeurX `make qwen35-s-runtime-test` | **PASS**：现有部分 S 测试；非安全验收 |
| NeurX `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py` | **PASS**，38 项，79.70 s |

## Seed–Stage3 和架构

`bin/s_seed test/native-external-abi/libc_labs.s /tmp/neurx-phase17-labs-seed.ir` 与在 S 根目录执行的 `bin/s_seed --emit-bin ...` 均成功，生成的兼容程序退出 0；这是 seed 的 C 兼容生成路径，不是 S native ABI PASS。

`S_SOURCE_ROOT=/app/shuwen/s bash src/cmd/dist/native-bootstrap-no-manifest.sh /tmp/neurx-phase17-bootstrap`：Seed 编译生成 native **Stage 1 PASS**（ELF/true-selfhost 验证通过）；Stage 1 编译 Stage 2 **FAIL**，`canonical semantic:2698:17: e1003: ambiguous overload`，见 `/tmp/neurx-phase17-bootstrap/stage2-compile.log`。新生成 Stage 1 编译 `libc_labs.s` 同样 **FAIL** unresolved external。Stage 2 运行、Stage 3 和 Stage 3 自编译 **BLOCKED**。本轮没有建立 seed ARM64 libc 运行结果。

Linux AMD64：internal native tests 如上，外部 libc **FAIL**。Linux ARM64：系统发现 `qemu-aarch64-static`，但未发现 ARM64 libc sysroot 或 `aarch64-linux-gnu-gcc`；**NOT TESTED**，而 ARM64 codegen 也静态拒绝外部函数。不能用模拟器存在或交叉编译代替 ARM64 程序的真实执行测试。

## 后续功能状态

- Native external symbol、libc open/close/pread/fstat/fsync、固定 FD、EINTR/短读/EOF、fstat 各字段、同步原语：**BLOCKED / NOT TESTED**。
- NeurX `qwen35_file_abi.s`、并发 Registry、完整性认证：**BLOCKED / 未实现**；没有跳过独立 ABI 测试提前集成。
- 完整 Core/Ownership/Borrow/ABI/Bootstrap 测试矩阵未完成；上表列出实际运行的检查及失败，不能将子集 PASS 解释为矩阵通过。
- 下一步优先：先解决 native pipeline 的外部符号元数据与安全 ABI 设计并修复 Stage 2 bootstrap 的歧义；分别在 AMD64、可执行的 ARM64 libc 环境中执行外部调用和文件/同步测试，之后再进入 NeurX 集成。
