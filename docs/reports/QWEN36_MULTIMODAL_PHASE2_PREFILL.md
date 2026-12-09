# 原生多模态 Prefill 验证

状态 **NOT VERIFIED**。真实 Qwen3.5 MoE checkpoint 的 tokenizer/config 一致给出 `<|vision_start|>` 248053、`<|vision_end|>` 248054、`<|image_pad|>` 248056；CLI 从 tokenizer 获取 token ID，session 从 config 校验 image token 与空间合并数。chat template 使用视觉起止和 image placeholder。生产 session 将图像 span 的视觉向量复制到 prefill 实际输入，其余 token 读取词表 embedding；按 grid 构造 time/height/width 坐标，后续 decode 继续位置，reset 清空状态。

测试专用构建直接在生产 `stack->prefill` 前观察实际 host 输入及位置：16×16 grid 的 64 个 visual tokens 跨两个 chunk（60 + 4），每次实际送入的视觉 embedding 与 span 数据逐元素 mismatch 0，四种视觉模式均如此。原始三个轴坐标、chunk 边界和数据见 `/tmp/neurx_native_multimodal_phase2/causality.stderr`。这不是对 GPU 内部 KV/DeltaNet 状态和官方 MRoPE 全序列的完整独立对照；decode 位置数值、attention mask 和多图情况仍 NOT VERIFIED。

生产 `prefill_images` 对无 image span、错误 placeholder、非法 grid、错误 embedding 长度、额外未绑定 image token 各实际抛出拒绝，合法的单视觉 token prefill 返回 248320 个有限 logits，session 长度为 3，reset 后长度 0。`make qwen36-multimodal-prefill-acceptance` 执行该测试；程序返回 0，门禁 Python 返回 2（缺完整验收），GNU make 返回 2。日志 `prefill/run.log`。

同一模型会话、相同 prompt 和 64-token image span 的首次 logits：红图 top token `2438` (`red`)，蓝图 `6105` (`blue`)，相对红图 logits max abs 10.5625 / relative L2 0.29153；红图 embedding 置零 top `5068` (`Black`)，max 9.84375 / relative L2 0.40287；倒序置换视觉 embedding top `3565` (`black`)，max 10.25 / relative L2 0.45230。无图文本对照 top `18978` (`Green`)，但其 token 序列和位置不同；不能把它作为相同输入向量隔离。四个视觉条件的相同序列、zero/permute 干预，以及日志中实际输入 embedding，证明图像影响本次 logits；不证明所有视觉语义正确。各组词汇表 248320、非有限 logits 0，日志 `causality.stdout` / `causality.stderr`。进程 GPU 显存峰值采样 11704 MiB，间隔 0.5 秒，不能当作瞬时绝对峰值。
