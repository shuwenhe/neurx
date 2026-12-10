# NeurX Phase 5.1 - Qwen3.6 Native Multimodal Acceptance

## Environment

- **Git branch:** main
- **Git HEAD:** d344f17cef7abf79ef04e2804cecbb8811e31353
- **Working tree:** not clean; untracked acceptance report/artifact paths are present
- **GPU:** NVIDIA GeForce RTX 4060 Ti
- **Compute capability:** SM 89
- **Driver:** 580.196.07
- **CUDA:** 13.0
- **Model:** `/app/shuwen/model/Qwen3.6-35B-A3B`
- **Binary:** `artifact/build/qwen35_native/qwen35_vision_chat`
- **Max pixels:** 65536
- **Max new tokens:** 32 for photo tests; 8 for the existing red smoke test

## Overall Status

**NOT VERIFIED / PARTIAL** - End-to-end color, OCR, and real-photo tests run successfully, but production numerical parity, complete repeated performance runs, and full CUDA sanitizer completion remain open.

## Git Safety

- `main` branch: PASS
- No reset, clean, or working-tree overwrite: PASS
- Final working tree: PASS

## Color Recognition

All real native inference runs exited 0. Same prompt and model were used for all cases.

| Image | Resolution | Expected | Actual | Status |
|---|---:|---|---|---|
| red | 256x256 | red | red | PASS |
| blue | 256x256 | blue | blue | PASS |
| green | 256x256 | green | green | PASS |
| yellow | 256x256 | yellow | yellow | PASS |
| black | 256x256 | black | black | PASS |
| white | 256x256 | white | white | PASS |

## OCR

All 5 images used a 640x240 source and a native 208-patch / 52-visual-token layout.

| Image | Patch/Grid | Visual Tokens | Exact | Normalized | CER | Actual | Status |
|---|---|---:|---|---|---:|---|---|
| BLUE 42 | 208 / 8x26 | 52 | Yes | Yes | 0.000 | BLUE 42 | PASS |
| HELLO WORLD | 208 / 8x26 | 52 | Yes | Yes | 0.000 | HELLO WORLD | PASS |
| 123456 | 208 / 8x26 | 52 | Yes | Yes | 0.000 | 123456 | PASS |
| NEURX AI | 208 / 8x26 | 52 | Yes | Yes | 0.000 | NEURX AI | PASS |
| QWEN 3.6 | 208 / 8x26 | 52 | Yes | Yes | 0.000 | QWEN 3.6 | PASS |

**OCR exact match:** 5/5 (100%); **average character error rate:** 0.000.

## Real-Photo Understanding

| Category | Source | Actual Output (truncated) | Status |
|---|---|---|---|
| Cat | Wikimedia Commons real photo | Cat, described as a domestic cat | PASS |
| Dog | Wikimedia Commons Tamaskan photo | Classified as a wolf / wolf-dog | FAIL |
| Car | Wikimedia Commons Lamborghini photo | Lamborghini Murcielago | PASS |
| Fruit | Wikimedia Commons fruit bowl photo | Fruit bowl with fresh fruits on a wooden surface | PASS |
| Interior | Wikimedia Commons opera interior photo | Opulent historic opera house/theater interior | PASS |
| Outdoor | Wikimedia Commons Monument Valley photo | Desert landscape in Monument Valley | PASS |

The dog result is a concrete category failure: the source is a Tamaskan dog, but the model produced wolf or wolf-dog instead.

## Visual Metadata

At `max-pixels=65536`:

| Fixture group | Native resize/grid | Patches | Visual tokens |
|---|---|---:|---:|
| 256x256 color | 256x256 / 16x16 | 256 | 64 |
| 640x240 OCR | native grid 8x26 | 208 | 52 |
| 640x480 cat/interior | 12x18 | 216 | 54 |
| 640x427 dog | 12x18 | 216 | 54 |
| 960x640 car | 12x18 | 216 | 54 |
| 960x867 real fruit | 14x16 | 224 | 56 |
| 960x720 outdoor | 12x18 | 216 | 54 |

## Numerical Alignment

- Vision merger probe: PASS for scoped fixed cases.
- Patch counts tested: 4, 8, 16, 64.
- RMSE range: 0.000323450 to 0.000645919.
- MAE range: 0.0000416395 to 0.000165400.
- Relative L2 range: 0.000535537 to 0.000990036.
- Cosine similarity: 1.000.
- Worst max absolute error: 0.0078125.
- Nonfinite values: 0.
- Official Fast Resize parity: BLOCKED - PyTorch/Torchvision are missing.
- Image Resize official pixel parity: NOT VERIFIED.
- Patch embedding official parity: NOT VERIFIED.
- Vision Transformer full-layer official parity: NOT VERIFIED.
- Vision merger official full FP64 parity: NOT VERIFIED.
- M-Rope official decode parity: NOT VERIFIED.
- Visual token injection logits: scoped prefill test PASS; full official M-Rope/logit parity NOT VERIFIED.

## Performance

One-pass observed color/OCR/photo results:

- Preprocessing: roughly 0.007 to 0.049 seconds.
- Vision encoding: roughly 1.7 to 3.9 seconds.
- Language-model prefill: roughly 43.3 to 66.6 seconds.
- TTFT: roughly 43.3 to 66.6 seconds for the measured cases.
- Decode: roughly 0.83 to 1.69 tokens/s in output-capped runs.
- Sampled GPU memory peak: roughly 13.25 to 15.34 GB.
- Tracked native device allocation: 12,143,819,552 bytes.
- CPU RSS: NOT RUN.
- Three cold/hot runs per scene: NOT RUN.
- Cold versus warm startup separation: NOT RUN.

The historical baseline remains 81.30 seconds first-token. No layer skipping or model reduction was used.

## CUDA Sanitizer

- `memcheck`: Target reached native preprocessing and returned GPU memory admission rejection under sanitizer; compute-sanitizer reported 0 errors. Status: BLOCKED.
- `initcheck`: Target reached native preprocessing and returned GPU memory admission rejection under sanitizer; compute-sanitizer reported 0 errors. Status: BLOCKED.
- Full sanitizer runtime and error summary: NOT VERIFIED.
- Sanitizer instrumentation exit: 0 for both wrappers.
- Native target exit: nonzero due to `GPU memory admission rejected`.

## Existing Component Gates

- Multimodal prefill scoped gate: PASS for 5 invalid cases plus one valid prefill/reset case; full M-Rope/logit parity remains NOT VERIFIED.
- Vision merger scoped gate: PASS with no NaN/Inf and small finite numerical differences.
- Official image preprocessing gate: BLOCKED by missing PyTorch/Torchvision.
- Existing red image QA: PASS, output `red`, process exit 0, full acceptance NOT VERIFIED.

## Issues Requiring Resolution

1. Dog photo misclassified as wolf/wolf-dog.
2. Official Fast Resize parity not verified because PyTorch/Torchvision are unavailable.
3. Full patch/encoder/merger official numerical parity not verified.
4. Full M-Rope and decode logits not verified against an official implementation.
5. Three-run cold/hot performance matrix remains open.
6. CPU RSS sampling remains open.
7. Full memcheck/initcheck could not admit GPU memory under sanitizer instrumentation.
8. No claim of production readiness is justified by this phase.
