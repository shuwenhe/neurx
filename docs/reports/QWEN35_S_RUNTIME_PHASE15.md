# Qwen3.6 S Runtime Phase 1.5

状态：**BLOCKED / 未完成**。E1、E2 均保持 PARTIAL；未进入 MoE、Layer 0 或 E3 验收。现有按路径读取的 Weight Session 不满足本阶段资源所有权或内容完整性契约，不能用于声明安全 checkpoint 访问。

## 仓库与变更

NeurX `main`，HEAD `aeef311570c924984e0f81e1be9d1ed2dc601ee6`；S `main`，HEAD `9a1619478cd1fe8a3f0f77ee4108b7e42c53a0f1`。未切换分支、提交或清理原有文件。S 仓库无修改。

本轮新增 `test/native-construction/qwen35_registry_capability_test.s` 和对应 `run_qwen35_registry_capability.sh`；补充 `qwen35_weight_session_test.s` 的真实专家 0、255 原始字节和绝对偏移断言；新增本报告。注册表文件只是语言能力探针，不是生产资源管理器。

## S 共享状态和所有权

`run_qwen35_shared_ownership_capability.sh` 实测编译失败：`e3052: borrowed reference cannot be stored in a local binding before lifetime checking is implemented`。这一错误不能证明其他所有权方案不可行。

新增单线程 S 探针实际编译执行通过：模块级整数状态跨函数共享，模拟的 generation 在关闭、重复关闭、重开后使旧整数失效，达到测试设置的上限后拒绝重开。该探针没有 clone、引用计数、view lease、FD、内存回收和并发，也未证明跨模块或多线程语义；不得用于生产。编译器源码有 mutex/atomic 声明，但其可用于该构建链的安全性和并发行为未验证。值复制句柄需要每次操作查询共享状态；要支持独立 clone 和防止重复 close，必须给每个 session/view 租约独立 ID 与 generation，而不能只为整个资源分配一个整数。

当前 `qwen35_close_session` 只关闭返回的值，原始副本仍可读取；权重视图也没有独立 lease。缺少已验证的线程安全控制块、每租约状态、计数溢出保护和关闭/读取线性化测试。基于这些实际缺口，生产共享所有权 **BLOCKED**；不是断言 S 语言必然无法实现。未关闭 borrow checker，也未用裸指针模拟所有权。

## 文件身份与完整性

当前 `qwen35_read_weight` 使用 `__host_read_binary_file_range(view.path, ...)`，没有保留打开的 FD，无法绑定 device/inode 或检测同大小修改；`model_manifest` 的 archive `file_size` 是基于张量末端的逻辑边界，不是通过 fstat 获得的实际文件大小。当前不能提供 FD 固定、fstat、ctime/mtime 保护或强内容完整性。

模型目录 `.cache/huggingface/trees/345d467b117d1fd5eda9b879a5988de9ae5f47a7.json` 含每个 LFS 分片的 `lfs_sha256`，对应下载 `.metadata` 也含 revision 和摘要。它是本地缓存，尚未独立认证来源和版本，不可直接视为可信安全根；本轮未对 26 个分片计算完整 SHA-256，也未验证它们与上游一致。可信版本需从独立认证来源获得并固定；如果从可信的完整文件 SHA-256 生成块哈希，必须先完整校验整个文件，安全保存所得块清单，并在每次读取时校验实际返回缓冲覆盖的块。仅在打开时 hash 或仅比较 fstat 无法防止之后的并发内容变更。固定 FD 对路径原子替换会继续访问原 inode；若契约要求拒绝替换，还需要比较路径与已打开对象的身份并定义删除行为。元数据检查也不能替代密码学验证。

建议的下一步：建立仅负责 open/fstat/pread/close 和加密摘要等底层能力的明确 S 可调用系统 ABI；在 S 管理每个独立租约及 generation，验证锁和失败路径；接入独立认证的 shard/block 清单并验证读取返回字节。必须明确覆盖读取中修改、资源关闭与并发读取的竞争；这些尚未实现。

## 本轮测试

| 命令 / 输入 | 预期 | 实际 |
| --- | --- | --- |
| `make qwen35-s-runtime-test` | 现有部分 S 测试通过 | PASS：tensor、包导入、真实权重 bounded view、checkpoint 元数据审计；目标明确提示不代表安全验收 |
| `test/native-construction/run_qwen35_registry_capability.sh` | 单线程状态和旧句柄探针通过 | PASS；不等于生产 lease |
| `test/native-construction/run_qwen35_shared_ownership_capability.sh` | 能借用并保存引用 | FAIL，e3052 |
| `test/native-construction/run_qwen35_file_mutation.sh` | 所有不符合完整性契约的变更拒绝 | FAIL，退出 14 = 同大小修改 2 + 原子替换 4 + 增长 8 被错误接受；截断和路径消失在既有 fixture 中被拒绝 |
| `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py` | Stage 1–3 回归通过 | PASS，38 项，80.22 s |

正常文件读取通过。修改后恢复大小、仅修改时间、读取期间修改和真正共享 session close 后读取尚未实现专门验证，**BLOCKED**；不以现有测试覆盖它们。文件删除被拒绝仅因路径不可打开，不代表固定 FD 或身份验证。

## 真实 checkpoint 范围

本轮 `make qwen35-s-runtime-test` 重新运行 S 审计，读取 26 分片、1045 tensor，其中 693 文本 tensor；该测试检查已解析元数据的 BF16、形状长度、重复与重叠条件，但不证明实际文件大小、内容摘要或所有预期张量语义。现有真实权重断言：Layer 0 router BF16 `[256,2048]`，offset 537242448，length 1048576；Layer 39 router 同形状，offset 1553997840，length 1048576；Layer 39 expert 255 down BF16 `[2048,512]`，offset 1551900688，length 2097152。新增 Layer 0 gate/up Expert 0、255 的 BF16 `[1024,2048]` 分别位于 1084230432、2153777952，长度均为 4194304；所选首尾字节由独立文件解析取得后加入 S 断言。上述是范围读取与部分原始字节核对，不是 GPU 计算或完整性认证。

## 性能与未完成工作

FD 数量、打开/读取次数、总读取字节、hash 时间、session/view/lease 创建释放及最终回收时间均未测量，不能估算。未执行完整分片 hash、固定 FD、同大小修改安全拒绝、按块验证或多线程 lease 竞争测试；因此 Phase 1.5 不满足完成标准。
