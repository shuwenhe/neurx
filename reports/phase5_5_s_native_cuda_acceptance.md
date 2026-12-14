# Phase 5.5 S Native CUDA 验收

## Git 与证据

- **PASS — 初始保护检查**：NeurX 开始位于 `main`、HEAD `31f471e23fba2f326d27fddca313961ab91b76bd`，S 位于 `main`、HEAD `88c2b6c6f298d392c5e5c1566983d2941378b228`。执行期间 NeurX HEAD 多次由外部进程更新，未由本工作提交、重置或切换；最终 HEAD 见最终状态。历史数据保留。
- **PASS — Phase 5.4 六个张量**：按照原 [清单](../artifact/acceptance/phase5_4/tensor_manifest.json) 逐项 SHA256 校验全部通过；六个张量均存在。已生成 [独立压缩归档](../artifact/acceptance/phase5_5_evidence/phase54_evidence.tar.gz)，归档 SHA256 `41f3ad55b15a53eabfc7f862545c7e5cafceb919f058e10af44d398e904c27e3`，归档本身也通过校验。现有 `.gitignore` 忽略 `.gz` 和二进制张量，所以该归档是本地证据，不保证被普通 Git 提交携带。

## S 外部调用和 ABI

- **PASS — AST/MIR/SSA 元数据定向测试**：现有纯 S signature、MIR→SSA metadata、call metadata 测试执行通过。
- **PASS — 当前源码编译器的 ELF 对象重定位**：隔离自举 stage1 对 S `extern "libc:labs"` 生成 AMD64 对象，`readelf` 显示正确的 `R_X86_64_PLT32 labs` 未定义外部符号及重定位。安装的旧 `bin/s_compiler` 在代码生成阶段报 `unresolved external function`，而基于当前源码的 stage1 能成功输出对象；不能把旧二进制结果归咎于当前前端。
- **PASS — 有限 S ELF 动态调用验证**：当前源码 stage1 生成可执行汇编，直接通过系统 `as` 和 `ld -dynamic-linker /lib64/ld-linux-x86-64.so.2 ... -lc` 链接系统 libc，所得 S 原生 ELF 在 `labs(-42)`、正数和零上实际退出 0；无 C/C++ 宿主包装。
- **PASS — 隔离编译器的 libc 链接修复；BLOCKED — 全量生产回归**：修改前当前源码 stage1 的正式 `build` 因 `ld -nostdlib` 报 `undefined reference to labs`。在 S 的 `native_build.s` 中加入 libc 外部调用动态链接分支后，基于修复源码重建的隔离 stage1 直接构建动态链接 ELF，并实际运行 `labs` 小整数测试退出 0；无外部调用的 S 程序仍生成静态 ELF，返回预期 42。未覆盖正式安装的 `bin/s_compiler`，完整自举和全量回归尚未通过。详见 [运行记录](../artifact/acceptance/phase5_5_evidence/patched_runtime_results.txt)。
- **FAIL — 64 位外部返回值**：纯 S 回归对 `labs(-1099511627776)` 使用实际动态 ELF 测试退出 7；当前 AMD64 生成器对所有外部非 void 返回执行 `movslq %eax,%rax`，截断 C long。该结构化 AMD64 后端以未标记机器整数表示常数；Phase 5.3 观察到的 tagged integer 属于另一条 seed standalone 后端，不能混为一谈。
- **BLOCKED — 完整 C ABI**：尚未实现区分 C int32/int64 的可靠类型约定，pointer、float、unsigned、多个参数和通用动态库尚无通过结果。S 测试源码：[libc_integer_regression_test.s](/app/shuwen/s/test/native-external-abi/libc_integer_regression_test.s)。

## S CUDA 和多模态

- **BLOCKED — S CUDA Driver Binding**：按照请求，C ABI 基础测试全部通过后才执行；尚未实际调用 cuInit 等 API。
- **NOT RUN — S 原生 GPU Vector Add**：尚无 CUDA 闭环或内存生命周期/错误路径验收。未用其他语言实现新 host 或 device 代码。
- **BLOCKED — 8-slot 40 层审计**：Phase 5.4 仅实际验证单样本输入、首 token logits 和输出一致；专家选择、各层计数与权重哈希尚未验证。现有生产路径是 C++/CUDA，实现新的 S 审计仍需先建立 S 运行能力。
- **NOT RUN — 完整 Initcheck**：40 层等价性前置条件尚未满足；未把早期退出时的 0 errors 当作通过。
- **BLOCKED — 生产 Tensor Capture、M-RoPE、Attention Mask**：Phase 5.4 真实生产融合输入的有限捕获仍可复核；默认关闭的完整生产捕获和真实 position/mask 尚未完成。新的实现受仅 S 约束。
- **BLOCKED — First Token Logits 官方对照**：完整官方模型仍未运行；内存约 31 GB、swap 8 GB、checkpoint 约 71.9 GB。没有使用不完整模型代替。
- **NOT RUN — 27 层 FP32 Attention 与 Merger**：先前仅单层固定输入结果，不能外推。
- **NOT RUN — 受控 warm 性能**：保留 Phase 5.4 低/中/高分辨率独立进程数据，不重复；固定上下文 warm 和多 token 吞吐尚未测量。

## 后续 S Runtime 迁移

先验证 S libc 动态链接修改并补齐类型明确的 C int32/int64、浮点和指针 ABI，以及可重复的 ELF 和错误路径测试；再以 S 直接调用 CUDA Driver 完成设备、上下文、分配、模块、kernel、回拷和清理，最后建立 S Device、Buffer、Tensor、Stream、Event 与 Allocator。不能用 C++ wrapper 充当 S host。
- **FAIL — 显式 i64 外部签名**：类型系统识别 `i64`，但隔离编译器对仅包含 `extern "libc:labs" func wide_abs(i64 value) i64` 的 S 程序报 `unsupported parameter type: main.wide_abs param=i64`；另一个调用测试报局部类型不匹配。该限制发生在对象/链接之前。
- **PASS — S C int 回归**：隔离修复编译器执行 [纯 S 测试](/app/shuwen/s/test/native-external-abi/libc_c_int_test.s) 退出 0，覆盖多次 `abs`、负数 `close` 和双参数 `dup2`；现有 4 项 metadata/libc 测试也通过。强制链接器失败时退出 1 且已有输出保持不变。
