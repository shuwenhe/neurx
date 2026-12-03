# Qwen3.6 Session 隔离（2026-12-03）

状态 **PARTIAL**。本轮以两个独立 `Qwen35ModelSession` 对象、各自 KV 和 DeltaNet state、各自 6 GiB 预算在同一进程交替运行真实权重；每个对象跟踪分配 4,884,970,272 bytes，预算不足以启用 28 槽专家缓存。顺序 A1→B1→A2→reset A→B2：A2 回答 Alice，B2 回答 Bob；reset A 后 B 长度保持不变，退出 0，原始日志 `artifact/build/qwen36_phase3_20261203_104812_KVfI1i/two_session.log`。销毁前后设备空闲内存分别采样 14,877,523,968 和 14,979,760,128 bytes，受其他进程波动影响，不构成长期无泄漏证明。

**BLOCKED（设计缺口）**：这两套对象重复加载权重、专家缓存和工作区；当前没有单一共享权重的 session manager，也没有可在单个 Runtime 上独立持有两个 KV/recurrent 状态的 API。两个对象交替调用并不证明并发、安全调度或服务级隔离；尚未对多输入数值交叉污染、并发与 30 分钟稳定性完成验收。
