# Qwen3.6 Phase 4 验收

状态：**PARTIAL**。更新：2026-12-03T09:45:23+00:00。

- 代码审计与 tokenizer：PASS；超限实测 6 项，合法边界实测 4 项，详见边界报告。
- 长 prefill profiling：PARTIAL；allocator 分类：PARTIAL。
- 多 token decode：NOT TESTED；稳定性：NOT TESTED。
- 证据支持的优化、独立 reference 前后对比、sanitizer：NOT TESTED。不得将历史实验当作本轮。
- 原始数据和命令：`artifact/build/qwen36_phase4_20261203_arSx8J/`。
