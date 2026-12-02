# Qwen3.5 MoE S Runtime：Tensor/BF16 进度

2026-12-02。NeurX 起始分支 main、HEAD aeef311570c924984e0f81e1be9d1ed2dc601ee6；S 仓库分支 main、HEAD 9a1619478cd1fe8a3f0f77ee4108b7e42c53a0f1。

## 范围与现状

- `src/runtime/device/device_tensor.s` 已有 dtype、shape、stride 和设备 buffer 描述；`device_abi.s` 提供设备内存、stream 和算子 ABI。现有 tensor view 未提供经本次验证的映射租约生命周期。
- `src/inference/runtime/model_manifest.s` 和 `src/model/formats/safetensors_embedding.s` 有 S 侧 manifest 和范围读取/BF16 解码；对本模型完整安全生命周期及所有 BF16 特殊值，本次未验收。
- 原有 Qwen checkpoint binding 和 GPU cache 仍采用 C++/CUDA；尚无满足 S-only 约束的生产权重会话、MoE、异步缓存调度或 Layer 0。
- `qwen35_tensor.s` 新增连续 shape/stride/字节数验证和有限 BF16 little-endian 解码；它不持有或释放内存，也不代表完整 FP32/BF16 算术支持。非有限 BF16 明确返回错误；负零符号未保留；BF16 舍入/编码未实现。

## 测试

| 命令 | 输入与预期 | 实际 |
|---|---|---|
| `test/native-construction/run_qwen35_tensor_runtime.sh` | `[2,3,4]` BF16 shape/stride/48 bytes；FP32 shape/60 bytes；零维、未知 dtype、元素/字节溢出拒绝；有限 BF16 1、-2、0.75、最小正 subnormal；非有限和非法字节拒绝 | PASS，退出 0。0.75、1、-2 精确比较，subnormal 为正且小于 1e-39；无完整数值误差统计 |
| `python3 -m pytest -q test/native-construction/test_qwen35_stage1.py test/native-construction/test_qwen35_stage2.py test/native-construction/test_qwen35_stage3.py` | 现有 Stage 1–3 回归 | PASS：38 项，79.10 秒。既有测试依赖 Python 调度，不代表 S-only Runtime 验收 |
| `/app/shuwen/s/bin/s_seed --compile-unit /tmp/qwen35-tensor.ir src/inference/runtime/qwen35/qwen35_tensor.s test/native-construction/qwen35_tensor_runtime_test.s` | 独立 S 编译单元 | PASS：生成 IR |
| 在 `/app/shuwen/s` 执行 `bin/s_seed --emit-bin /tmp/qwen35-tensor.ir /tmp/qwen35-tensor-seed-test` | 把 IR 链接为可执行文件 | FAIL：`emit_standalone_arm64_from_ir_file`、`emit_standalone_arm64_assembly_from_ir_file`、`emit_standalone_arm64_object_from_ir_file` 未定义。本次未修改 S 编译器。合并源码后使用 `s build` 的测试通过，但并非模块导入链验证 |

## 下一步

1. 补全 BF16 特殊值、符号零、FP32 到 BF16 的舍入和独立边界测试；建立不依赖合并源码的 S 模块编译与导入测试。
2. 在 S 中实现有所有权和越界检查的权重视图/会话，验证真实 checkpoint 的 manifest、分片和专家切片生命周期；明确适用的低层文件/设备 ABI。
3. 完成 S MoE 的生产接口与真实权重节点验证，再接入 DeltaNet、残差与 Layer 0；在真实全模型验收前保持 `runtime_supported=false` 和预检拒绝。
