# Qwen3.5 S Runtime Phase 1.1–1.3

2026-12-02。NeurX main/aeef3115；S main/9a1619478。S 工具仅在 /tmp 编译副本，未修改编译器仓库或现有可执行文件。

## 测试与结果

| 测试 | 输入、预期 | 结果 |
|---|---|---|
| `test/native-construction/run_qwen35_tensor_runtime.sh` | 连续 shape/stride、dtype 和溢出；BF16 位扩展与 FP32 位到 BF16 RNE；65536 BF16 原始模式循环；NaN quiet、符号零、边界舍入、上溢/下溢 | PASS；原始位结果精确一致。该测试不证明 S 浮点值的 bitcast、完整 FP32 输入空间或所有 payload 约定 |
| `test/native-construction/run_qwen35_tensor_import.sh` | S 编译驱动通过包名 `neurx.inference.runtime.qwen35` 导入实际生产文件，执行布局和舍入测试 | PASS；临时目录用符号链接提供驱动所要求的包目录布局，没有合并源码 |
| `test/native-construction/run_qwen35_weight_session.sh` | S manifest 打开真实第 1、2 分片；router shape `[256,2048]`、byte_count 1048576、绝对偏移 537242448、首 8 字节；专家 0/255 的 4 MiB 切片；越界、伪造范围、16 MiB 上限、关闭会话和跨分片拒绝 | PASS，范围读取结果为原始 BF16 字节；不构成数值前向 |
| `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py` | 既有 Stage 1–3 回归 | PASS，38 项、79.72 秒 |

## Seed 编译链

现有 `bin/s_seed --compile-unit` 可生成 IR；运行 `--emit-bin` 时的链接命令缺少 `standalone_arm64_backend.c`，产生三个 ARM64 未定义符号。当前源码 `src/cmd/compile/seed/code/native_backend.c` 已包含该文件，而现有二进制 `strings` 中的命令不包含它；二进制早于源码。依据现有 makefile 将当前 seed 编译到 `/tmp/neurx-qwen35-s-seed` 后，同样的 IR 可以链接；独立重新生成 IR、链接也成功，但执行报 `error[5] at 0:0: unknown arg value: int`。正式 `bin/s build` 的 package/import 测试成功，未绕过上述 seed 问题或改写编译器。

## 限制和下一步

- BF16 原始位 API 覆盖位模式转换；现有浮点解码函数依然拒绝非有限值、无法保证负零位，尚未提供实际 S float32 与原始位之间可验证的 bitcast；不要宣称完整 BF16 浮点 API 已完成。
- S 权重会话使用受限 pread，没有持久 mmap/文件描述符。关闭返回新会话值，旧拷贝仍可读取；没有跨拷贝撤销、并发租约、文件替换检测、映射所有权或 CUDA 缓存生命周期。现有 S manifest 本轮只验证指定分片和张量，未完成整个 checkpoint 的严格 shape/dtype/安全审计。
- 生产 S 模块的 package 导入经临时包目录符号链接通过；测试消费的是实际源文件。当前仓库原始目录结构仍需由项目构建配置正式接入。
- 后续先解决 S 位重解释与共享会话所有权、原始文件变化/截断和真实模型全分片边界，再完成 BF16/FP32 算子和 MoE。不要进入完整 MoE/Layer 0 验收，也不要放开 `runtime_supported=false` 或预检。
