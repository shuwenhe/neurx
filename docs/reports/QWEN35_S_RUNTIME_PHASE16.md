# Qwen3.6 S Runtime Phase 1.6

**状态：BLOCKED，未完成。** E1/E2 继续 PARTIAL；没有进入 MoE、Layer 0 或 E3。现有 Weight Session 按路径读取，不固定 FD，不能满足共享生命周期及完整性契约。

## 工作区

NeurX `main` HEAD `aeef311570c924984e0f81e1be9d1ed2dc601ee6`，S `main` HEAD `9a1619478cd1fe8a3f0f77ee4108b7e42c53a0f1`。未切换分支、提交或清理已有文件；S 仓库未修改。

本轮新增 `test/native-construction/qwen35_file_abi_capability_test.s`、`qwen35_syscall_capability_test.s`、`run_qwen35_file_abi_capability.sh` 和本报告。两个 S 测试是最小编译器能力复现，不是资源 ABI 实现。

## S 文件 ABI 和 Registry

已检查 `src/runtime/device/device_abi.s`、`device_tensor.s`、`src/inference/runtime/qwen35/qwen35_weight_session.s`、`qwen35_checkpoint_audit.s` 和 S `src/std/syscall.s`。前者声明 `extern "libc:..."`；后者声明 `__syscall0` 等，但是存在声明不等于当前 native 编译器能调用。

执行 `test/native-construction/run_qwen35_file_abi_capability.sh`：

- `extern "libc:qwen_file_open_readonly"`：FAIL，`unresolved external function: main.qwen_file_open_readonly`。
- `extern "intrinsic" func __syscall0(int nr) int`：FAIL，`unresolved external function: main.__syscall0`。
- `extern "c"` 和 `--emit-native-object` 的同类试验同样报外部函数未解析。`/app/shuwen/s/src/cmd/compile/internal/codegen/amd64_program.s:383` 显式拒绝 SSA 外部函数；当前 native 构建以 `ld -nostdlib` 链接单一对象。S 源中 syscall 声明及 device ABI 因而不是可用的已验证接口。

这具体阻挡本次构建使用普通外部 OS 适配器或通用 syscall 实现固定 FD；不是证明 S 语言原则上无法实现，S 编译器可扩展 ABI/codegen。`src/sync/mutex.s` 和 `src/sync/atomic` 中找到的对应单元主要是占位，尚无经过本构建链验证的并发锁。`run_qwen35_shared_ownership_capability.sh` 重现 e3052 借用引用限制；上一轮的单线程整数 generation 探针本轮通过，但并发安全、跨模块控制块、clone 和独立 lease 均未验证。

本轮没有实现 `file_open_readonly`、`file_get_identity`、`file_pread` 或 `file_close`，也没有实现并发 Registry。建议的边界是底层只负责系统 open/fstat/pread/close、同步原语和加密计算，S 管理资源和每个 lease 的独立 ID、generation、状态和计数。具体需先实现并验证编译器外部调用和参数 ABI，包括 S string/数组布局、错误传递、EINTR/短读、fd 重用和锁；关闭与读取通过 registry 锁及 in-flight lease 协调。不得将裸 FD 或单线程 generation 视为已解决所有权。

## 上游信息与内容完整性

本地 Hugging Face 缓存记录 revision `345d467b117d1fd5eda9b879a5988de9ae5f47a7`。独立查看上游 [固定 revision 的第 7 个分片页面](https://huggingface.co/Qwen/Qwen3.6-35B-A3B/blob/345d467b117d1fd5eda9b879a5988de9ae5f47a7/model-00007-of-00026.safetensors)，页面显示 SHA-256 `e8c05e23131b1dd45a455ec38cfac7db14667358268623c3938d00cf3e959a68`，与本地缓存对应字段一致。页面经外部浏览服务获取，本机直接 `curl` 请求 API 因 `SSL_ERROR_SYSCALL` 失败；未核实签名，未取得其他 25 个分片的独立认证摘要，未建立完整认证 manifest。

本轮执行 `/usr/bin/time -f 'elapsed_seconds=%e peak_rss_kib=%M' sha256sum /app/shuwen/model/Qwen3.6-35B-A3B/model-00007-of-00026.safetensors`：摘要与上述上游值一致，1.14 s，进程峰值 RSS 3836 KiB，分片大小 1096788232 字节。该结果只说明该次读取的第 7 分片完整文件哈希匹配上游发布页，不证明其他分片、不证明签名、不提供之后读取的防篡改保证，也不是 S runtime 哈希实现。

完整性 manifest、S SHA-256、可信块哈希及读取后验证均 **BLOCKED / 未实现**。文件和本地缓存可同时遭篡改；认证根应来自独立固定 revision 或经过认证的清单。对允许并发原地修改的文件，仅在打开时验证或仅作前后 fstat 不能保证返回字节的完整性，必须校验从固定 FD 实际读出的完整块，并保护其认证块清单；或使用经过验证的快照/不可变文件契约。

## 本轮测试

| 命令 | 预期 | 实际 |
| --- | --- | --- |
| `make qwen35-s-runtime-test` | 现有 S 子集测试通过 | PASS；明确不包含安全验收 |
| `test/native-construction/run_qwen35_file_abi_capability.sh` | 外部文件 ABI 和 syscall 可编译 | FAIL：均为 unresolved external function |
| `test/native-construction/run_qwen35_shared_ownership_capability.sh` | 借用引用可保存 | FAIL：e3052 |
| `test/native-construction/run_qwen35_registry_capability.sh` | 单线程 generation 探针通过 | PASS；不是并发 lease |
| `test/native-construction/run_qwen35_file_mutation.sh` | 全部变异拒绝 | FAIL，退出 14：同大小修改、原子替换、增长被接受；截断、路径消失被拒绝 |
| `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py` | Stage 1–3 通过 | PASS，38 项，80.55 s |

修改后恢复大小、mtime、读取期间变化、独立 lease close 后访问、固定 FD/路径替换、完整及分块 hash mismatch、manifest 签名错误均未执行，状态 BLOCKED；不能用现有 mutation 结果代替。多线程 acquire/release/close、FD 复用和异常退出测试均未执行。

## 真实 checkpoint

本轮 S 元数据和范围读取回归重新通过，覆盖 26 分片、1045 个 tensor、693 文本 tensor，Layer 0 Router、Layer 39 Router、Expert 0 和 Expert 255 的既有 shape/dtype/offset/length 及部分 BF16 字节断言。元数据检查 PASS 不代表文件身份、内容完整性或真实性 PASS。仅第 7 分片的离线完整 SHA-256 有独立上游页面比对；所有读取中的 file identity 和读出字节认证均未实现。

## 指标及下一步

除第 7 分片离线 hash 时间及其 RSS 外，FD 数、open/pread 数和字节量、session/lease 时间、并发吞吐和资源回收时间均 NOT MEASURED。下一步先为 S native 编译器增加可测试的低层文件及同步 ABI/正确链接路径；再实现 S registry 和并发测试、认证完整性 manifest 与返回块验证，最后重新运行完整文件变异和真实 checkpoint 验收。任何一步未通过均不能宣布 Phase 1.6 完成。
