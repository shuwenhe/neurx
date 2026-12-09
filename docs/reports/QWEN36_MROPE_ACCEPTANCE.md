# Phase 4 MRoPE 验收

**NOT VERIFIED。** 当前 `main` HEAD 为 `87be7f059dec8604e9b8a3fcfbe759809a9de294`，包含附件指定的 `2c8934d7` 祖先。上一轮测试在生产 prefill 前观测了 16×16 grid 的 64 个视觉 token、60+4 分块、T/H/W 三轴值及逐元素一致的输入 embedding；这不是对 GPU 实际 Q/K 旋转结果的独立数值验收。

本轮编译并运行 `test/native-construction/qwen35_image_positions_test.cpp`，退出 0；它仅覆盖已有 CPU position 测试，不能证明完整 MRoPE。`hybrid_attention_cuda.cu` 对 Q/K 实际调用 `multimodal_partial_rope` 并传入三个轴和 height/width section；尚未完成固定官方版本的 Q/K 独立比较、三种非对称 grid 全覆盖、decode 位置延续、16 步 cache 状态，以及 H/W swap、offset、section、decode start 的生产路径负对照。

跨 chunk、多个请求的 cache 与 DeltaNet state、mask 和数值契约仍未验证。既不能由输入 shape 或既有一例图片回答推出 PASS，也不能将本报告作为 Layer 0 数值验收。
