# Qwen3.6-35B-A3B 原生 CUDA 基线

本轮完成 18/30 个通过的基准样本。基线来自 42ccca14 冻结的原生 CLI，运行原始 BF16 checkpoint。硬件为 RTX 4060 Ti 16 GB，CLI 容量 2048 token，prefill chunk 为 32。

| 输入 | 输出 | 通过/要求 | Load s | TTFT s | Prefill tok/s | Decode tok/s | 峰值 MiB | RSS KiB | GPU 利用率 % |
| ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 1 | 3/3 PASS | 8.831 | 34.417 | 0.930 | — | 11999.000 | 359552.000 | 22.278 |
| 128 | 1 | 3/3 PASS | 8.753 | 104.026 | 1.230 | — | 11999.000 | 359504.000 | 29.737 |
| 512 | 1 | 0/3 PENDING | — | — | — | — | — | — | — |
| 1024 | 1 | 0/3 PENDING | — | — | — | — | — | — | — |
| 1900 | 1 | 0/3 PENDING | — | — | — | — | — | — | — |
| 2047 | 1 | 0/3 PENDING | — | — | — | — | — | — | — |
| 32 | 8 | 3/3 PASS | 7.480 | 27.016 | 1.185 | 0.775 | 11999.000 | 359608.000 | 27.061 |
| 32 | 32 | 3/3 PASS | 8.667 | 33.412 | 0.958 | 0.899 | 11999.000 | 359580.000 | 27.267 |
| 32 | 64 | 3/3 PASS | 8.656 | 33.285 | 0.961 | 0.890 | 11999.000 | 359508.000 | 26.491 |
| 32 | 128 | 3/3 PASS | 8.465 | 32.925 | 0.972 | 0.927 | 11999.000 | 359500.000 | 28.890 |

表中是通过样本的中位数。逐次值、区间、准确 token 数、文件摘要及证据路径在 [JSON](qwen36_benchmark.json)。Load 为 checkpoint 元数据与权重绑定时间之和。TTFT 从模型初始化、tokenizer 和 reset 之后计时。Decode 从第二个输出 token 开始，一次处理上一个 token，分子是实际 decode 步数。单输出场景只执行 prefill。

GPU 指标每 500 ms 在设备级采样，峰值包括桌面和 CUDA context 的开销。采取原样保留的系统页缓存，每个样本启动独立进程。显存控制器活动百分比保存在 JSON，DRAM 字节带宽缺少访问硬件计数器的权限。Memcpy 的实际字节与活动时间、各模块 kernel 时间来自独立插桩样本。 [Profiling](qwen36_profiling.md)

## 复现

从仓库根目录执行。需要本地 BF16 checkpoint、CUDA 工具和带有 Python `tokenizers` 的参考环境。若目标版本的原生代码已变更，可用 `git archive` 将基线提交导出到独立临时目录构建。

```bash
model=/app/shuwen/model/Qwen3.6-35B-A3B
run=$(mktemp -d artifact/build/qwen36_bench_XXXXXX)
make QWEN35_NATIVE_DIR="$run/bin" "$run/bin/qwen35_chat"
artifact/reference-env/bin/python tool/profiling/qwen36_benchmark.py --model "$model" --prompts "$run/prompts" --prepare-prompts
python3 tool/profiling/qwen36_benchmark.py --model "$model" --prompts "$run/prompts" \
  --binary "$run/bin/qwen35_chat" --output "$run/results" \
  --prefill 32 128 512 1024 1900 2047 --decode 8 32 64 128 --repeats 3
```

Prefill 输入以固定英文提示加重复词构造以控制长度，decode 输入使用固定的 32-token 英文提示。输入长度包含 NeurX 的对话边界。CLI 实际输入和输出数任一不符，样本标为 FAIL。测试使用合成固定输入，吞吐与提示内容、页缓存和 GPU 状态有关。

本轮原始日志目录为 `artifact/build/qwen36_perf_20261203_s5A7eY`。
