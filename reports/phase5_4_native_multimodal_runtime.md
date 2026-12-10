# Phase 5.4 Native Multimodal Runtime

## Git、证据和环境

- **PASS — 基线保护**：开始时 `main`，HEAD `d344f17cef7abf79ef04e2804cecbb8811e31353`；`.gitignore`、Phase 5.1/5.3 报告和第三次高分辨率结果已有未提交内容。执行期间外部提交 `f191e85ee84a47f43b0126781afe7ba3a2226980` 将这些内容纳入提交；之后外部提交 `b080b979bf3fda9709136a1ed03685fc32e990d4` 收录当时的 Phase 5.4 文本证据并新增忽略规则。未切换分支、重置、清理或提交，也未修改模型权重。
- **PASS — Phase 5.3 证据归档**：对 [Phase 5.3 归档](../artifact/acceptance/phase5_3_archive/) 在清单所在目录重新执行 `sha256sum -c SHA256SUMS` 全部通过。环境为 NVIDIA RTX 4060 Ti 16GB，driver 580.196.07；隔离官方参考为 PyTorch CPU BF16 和 Transformers 5.15。

## 生产多模态输入

- **PASS — 实际生产计算路径输入捕获，限定以下范围**：用与生产源码相同的模型计算、临时插桩版本实际执行历史 JPEG 完整问答。图片 SHA256 `05f6d0f407ce1485b7cb5258c54a0e7bbc00c37de62a824b6f615a60b619d434`，resize 352×160、grid 10×22，79 tokens、55 visual tokens，视觉 token 偏移 4。捕获包括 merger 返回的视觉 embedding、分块构造的语言层 combined input 和首 token logits；插桩源码、原始输出及二进制数据在 [证据目录](../artifact/acceptance/phase5_4/)。调用链为 `qwen35_vision_chat.cpp` 图像读取/预处理 → `Qwen35VisionEncoder::encode` → `prefill_images` 构造位置 → `Impl::run` 逐 chunk 注入 → `CompleteDecoderStack::prefill`。原始输出 ` BLUE 42\n`，4 token 触及预算，未记录 EOS，不能据此声称生成正常结束。
- **PASS — 使用同一生产视觉向量的语言输入对照**：官方 tokenizer 和 checkpoint 文本 embedding 加实际捕获的生产 merger 输出，与实际捕获的 `[79,2048]` 输入逐元素一致：max 0、mean 0、relative L2 0、cosine 1、NaN/Inf 0。见 [比较结果](../artifact/acceptance/phase5_4/input_comparison.json)。这证明该输入样本的注入位置和数值，不证明独立官方视觉 encoder 输出也一致。
- **BLOCKED — 完整无侵入 Tensor Capture**：临时版本并非可配置的默认关闭生产功能；未实际导出 merger 前最终视觉层、分离的文本 embedding、position IDs、attention mask，也未独立捕获栈入口设备 tensor。Phase 5.3 的固定布局 M-RoPE 对照不能替代这些捕获。不能将已捕获字段扩展为完整验收。
- **BLOCKED — 官方 First Token Logits 对照**：完整官方语言模型未运行；本机约 31GB RAM、8GB swap，checkpoint 约 71.9GB。原生 top-5 分别是 ` BLUE`、`BLUE`、` Blue`、` blue`、`Blue`（ids 54018、62158、8432、6105、10025）；官方 logits 和误差未知。

## Expert Cache 与 Initcheck

- **PASS — 8-slot 单样本有限对照；BLOCKED — 完整数值验收**：临时诊断版本显式 cache budget 2013265920 bytes，按 40 层每层 8 slots；不改变默认生产配置或路由/层数。两次运行的输入、视觉向量、首 token logits 全部逐值相同，top-5 一致，输出均为 ` BLUE 42\n`。[对照结果](../artifact/acceptance/phase5_4/cache8_comparison.json)。仍缺实际每层 expert selection、每个选中 expert 权重 SHA256 和 40 层执行次数，故不能认定所有前置条件通过。
- **PASS — 缓存实现审计（非完整运行验证）**：session 按 `top_k` 和每层独立内存计算最小容量；共享专家单独执行；cache miss 按 last-use 淘汰，expert 数据经同步 `cudaMemcpy` 上传。项目也有独立异步权重上传及 stream/event 管理，但不能由此推断本次专家缓存使用异步上传。此审计不替代逐层数值对照。
- **BLOCKED — 完整 Initcheck**：因为上述数值前置条件未全部满足，本阶段没有运行 8-slot initcheck。Phase 5.3 实际 initcheck 由于 expert cache allocation 失败退出 1，提前终止的 `0 errors` 不构成 PASS。Phase 5.2 完整 memcheck 退出 0、0 errors；见 [Phase 5.3 报告](phase5_3_multimodal_acceptance.md)。

## Vision Attention

- **PASS — 单固定输入 CUDA FP32 诊断；BLOCKED — 端到端精度和性能判定**：同一真实层 26 RoPE 输入，原生 BF16 中间路径与官方 CPU SDPA 的 attention output relative L2 0.00446058；独立 CUDA FP32 QK、softmax、AV 并按 BF16 输出的对照为 0.00133504，max error 0.0625、mean error 0.00022513，NaN/Inf 为 0。单次 CUDA event kernel 时间 3.94794 ms，显式分配 7152640 bytes。见 [CUDA 对照](../artifact/acceptance/phase5_4/attention_fp32_cuda_comparison.json) 和 [CPU 对照](../artifact/acceptance/phase5_4/attention_fp32_cpu.json)。这是单样本比较，缺少同条件 BF16 kernel 时延，不能外推生产性能。
- **NOT RUN — 27 层和 merger 的 FP32 路径回归**：无全层 FP32 路径、层输出、merger 及端到端延迟和显存对照；未修改生产 attention。Phase 5.3 的 27 层结果保留在 [层指标](../artifact/acceptance/phase5_3_analysis/vision_layers.csv)。

## S Native CUDA

- **FAIL — S 直接 C ABI 最小复现**：独立 C 文件定义 add、multiply、add_double、get_pointer；实际 S 双整数调用 `s build` 在链接前报 `unresolved external function: main.add`，见 [复现](../artifact/acceptance/phase5_4/s_abi/)。因此还没有验证参数、返回值、浮点、指针及动态链接。S 原生代码生成一条实现路径声明只支持 signed C int；seed standalone 路径对未知调用生成 `s_fn_...`，不能仅靠符号改名处理内部 tagged integer。
- **BLOCKED — S CUDA Driver 与 GPU vector add**：C ABI 前置失败，故未宣称 cuInit、context、设备内存、kernel 或清理成功；没有用 C++ host wrapper 冒充 S 原生调用。

## 性能

- **PASS — Phase 5.3 高分辨率三次独立进程数据保留**：195.558、189.678、198.088 秒，平均 194.441 秒；页缓存未清空，不能称为完全冷启动。未重复高分辨率三次测试。
- **BLOCKED — 同条件 warm session**：已有多轮上下文逐次增长；不能把不同上下文当作重复。低、中分辨率结果另见下方更新，采样峰值均为观测峰值，不保证捕获瞬时峰值。

| max-pixels | 首次历史进程 TTFT s | 本次进程 2 TTFT s | 本次进程 3 TTFT s | 本次进程显存采样峰值 MiB |
|---:|---:|---:|---:|---:|
| 65536 | 70.849 | 70.027 | 77.249 | 11704 / 11704 |
| 131072 | 109.986 | 112.086 | 110.461 | 11704 / 11704 |
| 262144 | 195.558 | 189.678 | 198.088 | 11704 / 11704 / 11704 |

- **PASS — 低、中分辨率两次补测及历史单次首轮形成各三次独立进程样本**：同一苹果、提示及 8 token 预算，四次新运行均退出 0、输出 ` red\n`，未检测到其他模型进程。数据分别见 `perf_65536_run_{2,3}.json`、`perf_131072_run_{2,3}.json`；包含 preprocessing、vision、prefill、单 token decode、整卡和进程显存、CPU RSS。历史首次来自 Phase 5.2 三轮会话的第一轮，后两轮不计入此比较。操作系统页缓存没有清空，故 **BLOCKED — 严格冷启动**；单 token decode 不足以建立稳定吞吐。
- **PASS — CPU 回归**：`python3 -m pytest -q test/native-construction/test_qwen35_image_preprocess.py test/native-construction/test_qwen36_acceptance_cli.py`，8 passed；`git diff --check` 通过。

## 待完成

1. 在默认关闭的生产诊断机制中捕获实际 position IDs、mask、分离的 text/vision tensor 和 layer 0 输入，并测试开启/关闭对输出的影响；官方完整 logits 的资源限制仍需解决。
2. 为不改变缓存行为的路由、expert 权重哈希和逐层执行建立观察手段；完成 8-slot 全部数值前置验证后，再独占 GPU 执行完整 initcheck。
3. 扩展 FP32 CUDA 路径到全层并比较 merger、latency 和显存；不以单层误差改善直接替换生产实现。
4. 在 S 编译器中建立真实 C ABI 回归并修复整数、浮点、指针及动态符号调用，再开展直接 CUDA Driver vector add。

- **BLOCKED — 数值二进制的 Git 持久化**：外部提交的 `.gitignore` 忽略 acceptance 下的 `.f32`、`.npy` 和图像，张量仍在本地，SHA256/统计在 [清单](../artifact/acceptance/phase5_4/tensor_manifest.json)，但它们不会随普通 Git 提交自动携带；需另行选择适当的归档或制品存储。FP32 CUDA 日志也受现有 `*.log` 忽略规则影响。
