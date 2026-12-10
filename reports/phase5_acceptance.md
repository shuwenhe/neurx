# NeurX Phase 5 Acceptance Report

**Date:** 2026-12-10
**Status:** BLOCKED overall

## 1. Git

- Branch: `main`
- HEAD: `b60458d1457a25ba139c66c198a326351c8c73aa`
- Starting working tree: clean
- No branch switch or commit was made.

## 2. Hardware and software

- OS: Linux 7.0.0-44-generic, x86-64
- CUDA compiler: 12.0.140
- NVIDIA driver: unavailable to the process
- `/dev/nvidia*`: absent
- `nvidia-smi`: failed with inability to communicate with the NVIDIA driver
- Official reference: Transformers `5.15.0`, Torch `2.6.0+cu124`, Torchvision `0.21.0`, Pillow `10.2.0`

## 3. Modified files

- `src/runtime/model/qwen35_native_image.cpp`
- `scripts/qwen36_phase5_preprocess_acceptance.py`
- `makefile`

## 4. Root cause and fix

The restricted-resolution text card previously exposed resize differences:

- Before: native versus Pillow max absolute error `0.0862745047`
- Before: native versus official fast processor max absolute error `0.0862745047`
- First restricted-resolution difference: patch `50`, element `121`

The root cause was the resize implementation:

- It used a non-Pillow pixel-center mapping.
- It did not use the Pillow bicubic coefficient boundaries and normalization exactly.
- It rounded the horizontal/vertical intermediate image instead of preserving the correct resize chain.

The implementation now uses:

- Pillow-compatible bicubic coefficient `a = -0.5`
- `center = (x + 0.5) * scale`
- Pillow-compatible coefficient support and edge bounds
- Separate normalized horizontal and vertical passes
- 8-bit per-pass rounding matching Pillow 10.2

Post-fix independent Pillow comparison:

- The fixed text card and resize fixture diagnostics report max absolute error `0.0`
- Relative L2 `0.0`
- No NaN or Inf values

Official fast processor comparison differs from the Pillow/native 8-bit implementation only at the 8-bit normalization boundary for some resized RGB fixtures, up to `1/127.5`, equivalent to one quantized unit.

## 5. Phase status

| Phase | Status | Evidence |
|---|---|---|
| Git and environment baseline | PASS | main, clean start, HEAD recorded |
| 12-fixture native preprocessing | PASS | `make qwen35-vision-preprocess-test` |
| Pillow patch unit tests | PASS | 3 Python unit tests |
| Native red C++ test | PASS | red patch order and normalization |
| 800 patch / 200 visual token sample | PARTIAL / BLOCKED | Preprocessing and patch grid verified; full vision encoder blocked by GPU |
| Vision Transformer layers | NOT RUN | Requires CUDA device |
| Vision merger | NOT RUN | Requires CUDA device |
| M-RoPE / multimodal injection | NOT RUN | Requires CUDA device |
| Semantic QA acceptance | BLOCKED | GPU unavailable |
| CUDA memcheck | BLOCKED | `compute-sanitizer` terminated before first instrumented API call |
| CUDA initcheck | BLOCKED | `compute-sanitizer` terminated before first instrumented API call |
| Racecheck / synccheck | NOT RUN | no CUDA launch possible |
| Performance baseline | NOT RUN | no CUDA workload possible |
| Text inference regression | NOT RUN in this run | no CUDA device; existing historical reports are not counted as current evidence |

## 6. 12-fixture preprocessing result

The fixed target produced a PASS report at `/tmp/neurx_phase5_acceptance/phase5_preprocess_report.json`.

The 12 cases were:

1. red
2. blue
3. green
4. white
5. black/white
6. RGB gradient
7. checkerboard
8. BLUE 42 text card
9. nonsquare image
10. odd-size upsample
11. downsample
12. natural photo

No case contained NaN or Inf. The resized BLUE 42 card was `220` patches and `55` visual tokens at the fixed 65536-pixel limit. The default-resolution text card remains `800` patches and `200` visual tokens with a `20 x 40` grid.

## 7. CUDA memory safety

Both commands were attempted with the repository wrapper:

```bash
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- \
  artifact/build/qwen35_native/real_model_probe \
  /app/shuwen/model/Qwen3.6-35B-A3B
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- \
  artifact/build/qwen35_native/real_model_probe \
  /app/shuwen/model/Qwen3.6-35B-A3B
```

Both returned exit 255 and reported:

`Target application terminated before first instrumented API call`

Status is **BLOCKED**, not PASS.

## 8. Unresolved items

- Restore NVIDIA device/driver visibility.
- Run complete vision encoder layer dumps.
- Run full vision merger comparison.
- Run multimodal M-RoPE and prefill/logit verification.
- Run semantic QA for red, blue, green, OCR, apple count, cat, and Chinese text.
- Run memcheck, initcheck, racecheck and synccheck on live GPU workloads.
- Run cold/hot performance baselines.
- Run text English/Chinese/math/multiturn/reset/MoE/DeltaNet/full-attention/KV-cache regression.

## 9. Reproduction

```bash
cd /app/shuwen/neurx

git branch --show-current
git status --short
git rev-parse HEAD
nvidia-smi
nvcc --version

python3 -m unittest discover -s test/native-construction \
  -p 'test_qwen35_image_preprocess.py'

make qwen35-vision-preprocess-test

python3 scripts/run_cuda_sanitizer.py --tool memcheck -- \
  artifact/build/qwen35_native/real_model_probe \
  /app/shuwen/model/Qwen3.6-35B-A3B

python3 scripts/run_cuda_sanitizer.py --tool initcheck -- \
  artifact/build/qwen35_native/real_model_probe \
  /app/shuwen/model/Qwen3.6-35B-A3B
```
