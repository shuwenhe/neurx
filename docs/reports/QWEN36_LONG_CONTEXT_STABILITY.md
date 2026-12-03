# Qwen3.6 长上下文稳定性

状态：**NOT TESTED**。更新：2026-12-03T09:45:23+00:00。

30 分钟持续多轮、10 次连续请求、交替长度与 reset 尚未完成。

session 重复创建/销毁及各类别实际分配释放记录见 `stability/session_*`；在数据完整前为 NOT TESTED。CUDA reserved、cache 命中/淘汰及碎片不能仅凭设备显存推断。
