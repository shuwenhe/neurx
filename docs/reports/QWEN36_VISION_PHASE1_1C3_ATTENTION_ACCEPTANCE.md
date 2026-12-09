# Qwen3.6 Vision Phase 1.1-C3 Attention 工程验收进度

日期：2026-12-09。**Independent Full Attention Chain：NOT VERIFIED。** 本次增加公共入口与部分极端解析测试，未满足全部 C3 工程验收条件。

## Git 与环境

开始时 `main` / `2c8934d74bec41aed751599446b92def081d5322`，makefile 存在此前修改，B/C 全部未跟踪文件保留。RTX 4060 Ti 16 GiB，driver 580.159.03，NVCC 12.0.140；开始时设备空闲约 14525 MiB。新产物均位于 `/tmp/neurx_vision_phase1_1c3/`。未修改模型、S 编译器、生产 CUDA 或现有二进制，未创建 commit。

## C2 结果一致性

已根据 `/tmp/neurx_vision_phase1_1c2/run_v2_{normal,pattern2}.log` 修正 C2 JSON：真实 Layer 0 输出投影已执行，记录两种输入与五个网格的 10 组完整链 max abs、RMSE、mean abs 和非有限值；状态仍为 NOT VERIFIED，因为完整 FP64 链、各阶段契约和边界覆盖未完成。不得把已执行的真实投影描述为未开始。更新 gate 的结果范围同样反映这一事实。

## 公共接口验证

新增 `test/native-construction/qwen36_vision_1c3_public.cu` 调用实际 `qwen35_vision_attention`，构造 QKV 投影的三个恒等矩阵，使公共入口的 Q、K、V 都等于独立输入，投影使用真实 Layer 0 输出权重/bias。将结果与从相同 QKV 直接调用生产 rotate、attention kernel 和 production output projection 的分离调用比较。2×2、2×4、4×2、4×4、8×8 五组输出逐元素一致（max abs 0，非有限值 0）；非法 1×1 grid 被拒绝。这个测试验证了公共入口在特定恒等 QKV 下的编排、shape 和 bias 路径，不等于覆盖任意独立 Q/K/V，且独立调用共享生产 kernels，不能当数学正确性证明。未注入 CUDA 故障检查所有错误传播分支。

## 解析及 RoPE 测试

保留 C2 的 single token、零 Q/K 均匀分布、constant V、非因果贡献、单 head V 隔离。新增 `test/native-construction/qwen36_vision_1c3_extreme.cu`：4 token、16 heads 的显著主导正负混合 score、全部相等大负 score 和相等非零正 score；手写输出和有限性检查均 mismatch 0，主导 score 的最大位置正确。这些例子验证稳定 softmax 的部分行为；未直接观测概率、概率和或完整 shift invariance，非零 Q/K head 隔离尚未系统覆盖。

C1/C2 五网格已有独立坐标与 BF16 结果对照及 V 不变测试；零位置、单维、高/宽轴独立、FP64 旋转范数及量化范数的完整性质矩阵尚未执行，2D RoPE 总体验收仍 NOT VERIFIED。视觉二维 RoPE 不与文本三轴 MRoPE 混用。

## 中间观测、参考和误差传播

生产公共路径无默认关闭的完整 trace；目前 Q/K rotate 与 AV 可通过直接 kernel 调用观察，scratch 保存 BF16 scaled score，其他 QK FP32、softmax maximum/denominator/probability、AV FP32 和投影 pre-round 尚未直接或通过验证 trace 观测。C2 CPU 参考是 BF16 语义路径，CPU 从原始 Q/K/V 独立计算并使用真实输出投影；没有完成不舍入的 FP64 数学全链，不能将两条参考混为一谈。

C2 64 token 模式 1 投影前 max abs `6.10352e-5`、全链输出 max abs `0.00390625`，同输入隔离投影逐元素一致。C2 对每个输出计算 AV 差的绝对权重传播上界和条件性 dot/bias/BF16 模型，当前两个模式未出现界超出；尚未逐点计算有符号 predicted delta、捕获 CPU/GPU pre-round 与中点，因此不能将不同位置的两个最大值解释为某一元素放大 64 倍，也不能宣布投影误差传播验收通过。cuBLAS 内部规约树未知，条件界不能冒充无条件证明。

## 自动门禁、负对照与安全

继续使用 `make qwen36-vision-attention-acceptance`；脚本输出 JSON，保留 C1/C2 七项位置、transpose、scale、mask、head、projection layout、bias 负对照，新纳入公共入口和三个极端案例。局部正例及负对照结果依执行生成，完整链仍 NOT VERIFIED，脚本返回 2（make 将非零目标作为失败）。Norm/QKV 的 B5 gate 未删除或弱化。

本次公共入口与极端程序分别实际执行 memcheck 和 initcheck，四项均 `ERROR SUMMARY: 0 errors`；日志在 `/tmp/neurx_vision_phase1_1c3/{public,extreme}_{memcheck,initcheck}.log`。C2 两种模式的实际 sanitizer 数据见其报告；本次未对所有 C3 目标、RoPE 性质/trace 或完整最终 gate 程序完成全部覆盖。

## 性能、显存及契约

未执行要求的正常路径 3 次 warmup + 10 次测量；RoPE、合并 attention、输出投影和整链的 min/median/mean/P95/max，以及分配基线/跟踪峰值/进程采样峰值均 NOT VERIFIED。C1 的单次 event 数据不是 C3 的完整性能验收。结构负对照及局部 BF16 断言提供有限证据，但完整 RoPE、QK、scale、softmax、AV、投影及整链的独立阶段容差与全 FP64 对照尚未建立，因此不声称工程门禁通过。

## 最终状态

| 项目 | 状态 |
|---|---|
| BF16 RNE | PASS（B5 20 个 FP32 位模式有限范围） |
| Norm 1 / QKV | NOT VERIFIED（B5 债务） |
| 2D Spatial RoPE | NOT VERIFIED（局部固定输入通过，性质矩阵缺失） |
| QK Score / Scaling / Softmax / Attention × V | NOT VERIFIED（部分解析案例通过，阶段观测与契约未完成） |
| Head Concatenation | NOT VERIFIED（公共入口恒等 QKV 路径一致，非零多 head 解析不足） |
| Output Projection | NOT VERIFIED（真实权重局部结果和公共入口一致，pre-round 传播分析未完成） |
| Independent Full Attention Chain | NOT VERIFIED |
| MLP | NOT STARTED |
| Full Layer 0 | NOT VERIFIED |

**阻塞分类：**目前没有确认的生产缺陷；剩余是阶段观测、独立 FP64 链、数值契约与性能/显存测试基础设施缺口。多图/视频等未要求特性不属于本范围。可依用户授权用独立输入开展 MLP，但不得声称 Attention 或 Full Layer 0 已验收。
