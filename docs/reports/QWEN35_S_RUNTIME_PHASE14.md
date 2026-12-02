# Qwen3.5 S Runtime Phase 1.4：所有权与 checkpoint 安全

2026-12-02。结果：**未通过阶段验收**。NeurX 起始 `main` / `aeef311570c924984e0f81e1be9d1ed2dc601ee6`，S 起始 `main` / `9a1619478cd1fe8a3f0f77ee4108b7e42c53a0f1`；两个仓库均未切换分支或提交。S 仓库起始工作区干净，NeurX 起始已有未跟踪文件，均保留。

## BF16 / FP32

`test/native-construction/run_qwen35_tensor_runtime.sh`：**PASS**。输入包括 65,536 个 BF16 原始位模式的 BF16→FP32 位扩展及回转、正负 Inf/零、正负 NaN quieting/payload、最小 subnormal、中点 RNE、正负上溢及 normal/subnormal 边界；位级结果按测试预期精确一致。它没有穷举 2^32 个 FP32 位模式。

`qwen35_bf16_to_fp32_bits` 和 `qwen35_fp32_bits_to_bf16` 是整数位模式接口，不是 float/int bitcast。当前 `qwen35_bf16_decode` 仍拒绝非有限值且未保留负零。对编译器和标准库检索未发现已验证的安全 float/int 位重解释接口；本轮没有用数值转换冒充 bitcast。实际 FP32 浮点值与 uint32 位模式互转：**BLOCKED / 未验证**。

## 所有权与会话

现有 S session 是值语义的有界范围读取描述符，不持有 mmap 或文件描述符；每次读取按路径重新打开文件。`qwen35_close_session` 仅使返回的新值无效，不能撤销先前复制的 session。`run_qwen35_weight_session.sh` 的关闭后及原副本行为按现有契约通过，这不是共享引用/租约验收。

`test/native-construction/run_qwen35_shared_ownership_capability.sh`：**BLOCKED**，编译退出 1，`e3052: borrowed reference cannot be stored in a local binding before lifetime checking is implemented`。该最小样例尝试保存 `&mut owner` 并经别名撤销。现有 S 编译器源码检索未发现经验证的通用原子引用计数或 float bitcast；这不证明语言绝无其他实现路径。本轮未用裸指针或虚假引用计数替代。唯一 mapping owner、clone/release、view lease、并发原子性、double release、引用计数溢出和旧句柄防 ABA 均未实现或验收；unmap 不适用当前 pread 路径。

## 真实 checkpoint 元数据

`test/native-construction/run_qwen35_checkpoint_audit.sh`：**PASS（元数据范围）**。S manifest 读取真实 26 分片、1,045 个张量；按前缀计数 693 个文本张量，所有读取到的 dtype 为 BF16。新增 S 检查逐项检验正数 shape、元素/字节乘法溢出、dtype 宽度、offset/length 一致、分片内重叠和重名、跨分片重名；合成负例覆盖重叠、重名、乘法溢出。现有 parser 检查每个张量首末字节可读及 index 名称存在。

独立只读 `stat -c '%n %s' /app/shuwen/model/Qwen3.6-35B-A3B/model-*-of-00026.safetensors`：26 文件，总大小 **71,903,776,776 bytes**，最小 1,096,460,608、最大 3,996,199,712 bytes；明细为 `/tmp/neurx-qwen35-shard-sizes.txt`。这是审计时刻的路径大小，不是 S session 固定文件身份的保证。

`run_qwen35_weight_session.sh`：**PASS**。真实 Layer 0 router：BF16 `[256,2048]`，offset 537242448，1,048,576 bytes，首字节 `[179,59,...,60]`；Layer 0 expert 0/255 gate/up 为 4,194,304 bytes；Layer 39 router：offset 1553997840，1,048,576 bytes；Layer 39 expert 255 down：BF16 `[2048,512]`，offset 1551900688、2,097,152 bytes，首字节 `[166,186,...,187]`。测试覆盖索引 -1/256、跨会话、伪造范围及读取上限。

**未完成的全量保证**：S `archive.file_size` 实际是最大 tensor end 的推导值，不是 OS stat；本轮未验证每项 index→实际 shard 对应、全部 693 项逐层期望 shape、所有实际文件末尾/尾随字节，亦未验证打开后文件身份稳定。不能将上述测试称作完整 checkpoint 安全审计通过。

## 文件变化与读取错误

`test/native-construction/run_qwen35_file_mutation.sh`：**FAIL，退出码 14**。使用临时合成 safetensors，由 S 测试修改文件：截断后短读及文件移走后的读取被拒绝；同大小原位修改（位 2）、同大小原子替换（位 4）及文件增长（位 8）仍被接受。该失败测试刻意不包含在部分检查 target 中，避免把已知失败伪装成通过。当前没有文件身份、长度或时间戳快照与持有文件描述符；即使未来加入元数据检查，也不能宣称阻止并发原位内容修改。

## 模块构建与回归

- `make qwen35-s-runtime-test`：**PASS（部分检查）**，包含 BF16/Tensor、真实 S package import、真实权重范围读取和元数据审计。驱动通过临时符号链接满足其包目录规则；这是实际模块导入，尚不是消除临时布局的正式项目包配置。target 明示不代表安全验收。
- `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py`：**PASS 38 项，79.54 秒**。
- 本机为 x86_64；S 包在 AMD64 上构建并运行；ARM64 未构建、未运行，不能宣称兼容。
- `s_seed` 旧二进制链接时缺少 ARM64 backend 三个符号；先前使用当前源码在 `/tmp` 构建的 seed 可生成 IR 并链接，但执行时报 `unknown arg value: int`。这与本轮 session 修改无关，未修改 S 编译器或覆盖二进制；完整 ARM64 seed/执行仍 **BLOCKED**。

## 后续优先级

1. 建立受验证的 S 共享控制块/句柄、原子同步及显式引用/租约回收语义；在此之前保持 pread 的局限性可见，不宣称共享所有权安全。
2. 设计持有文件描述符的文件身份及尺寸检查 ABI、短读和并发修改契约；使 mutation 测试通过，并补充读取期间并发变化测试。
3. 用独立文件大小和 index→shard 对应、全层精确 shape manifest 加强检查；建立正式 S 包布局与 ARM64 测试。
4. 验证 S float/int bitcast 及完整浮点接口。E1/E2 仍 PARTIAL，`runtime_supported=false` 和预检保持；不进入 MoE/Layer 0/E3 正式验收。
