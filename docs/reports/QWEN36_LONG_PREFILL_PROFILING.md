# Qwen3.6 长 Prefill Profiling

状态：**NOT TESTED**。更新：2026-12-03T08:57:52+00:00。

本轮受控长 prefill trace 尚未完成。Nsight Systems 环境探针返回码 0，但提示 importer 不存在，只生成 `.qdstrm`；已构建现有 CUPTI+大块 `pread` 采集器并排队。历史 profiling 不作为本轮数据。
