# Qwen3.6 Multimodal Phase 6 — validation in progress

Status: **NOT VERIFIED**. This is an interim baseline, not production acceptance. Existing scoped PASS results below do not imply that the Phase 6 acceptance criteria have passed.

## Baseline and provenance

- Audit: 2026-12-15 (Asia/Shanghai), branch `main`, initial HEAD `ac01a041ddb323c7206af94197087fcb4db1991e`; initially clean working tree.
- Model `/app/shuwen/model/Qwen3.6-35B-A3B`; `config.json` SHA256 `93a4693fa9d8392fbfccd4b3c9873f4bfdcb14fdede978b123d07d19675efe99` (configuration identity only, not a weights integrity check).
- RTX 4060 Ti, 16380 MiB; NVIDIA driver 580.196.07, driver-reported CUDA 13.0; nvcc 12.0.140. Desktop processes were active; no unrelated process was terminated. Host: 31 GiB RAM, 8 GiB swap.
- Historical Phase 3 temporary directory `/tmp/neurx_native_multimodal_phase2` is absent. Repository image fixtures and Phase 5.6.1 artifacts were present. Historical results apply to their documented revisions and settings only.

## Baseline matrix

| Area | Status | Evidence and scope |
|---|---|---|
| Native build | PASS | Forced current-source build below; executable SHA256 `39a3e73af99b33dbf573b234d4fae3e1ce8c20a829f01d8bc31e3740973282bf`. Build emitted unused-function warnings. |
| Current single-image smoke test | PASS | One red image, one prompt, 4-token budget, output ` Red`; process exit 0. This is not a semantic benchmark. |
| Text-only smoke test | PASS | Existing text executable returned `4` for 2+2, exit 0; its SHA256 is `51ac4ed2302cccd97b470fbc1d36c64ed1b7070580cfdcc9d47f7a0fa4460a18`. It was not freshly rebuilt in this phase. |
| Preprocessing | NOT VERIFIED | Current existing Python tests: 3 passed. Phase 5.6 reports one sample equal to official slow processor; broader official processor equivalence remains unverified. |
| Vision and language numerical equivalence | NOT VERIFIED | Phase 5.6.1 measured 27-layer cross-injection, attention rounding effects and router tie differences; formal tolerances and root causes remain open. Historical first-token logits relative L2 0.33885 on one sample. |
| Formal 60-sample semantic suite | NOT VERIFIED | Phase 5.6.1 reports a 10-image OCR comparison and scoped color/photo results, not the requested 60-sample suite. |
| Multi-turn and reset | NOT VERIFIED | Historical five-turn single-image test passed in its limited scope. Ten turns, image replacement and session reset remain unverified; current CLI has no reset or replacement command. |
| CUDA safety | NOT VERIFIED | Current binary: full red-image question-answering memcheck exited 0 with 0 errors for this one workload. Historical Phase 5.6.1 initcheck passed on a different binary SHA `53a93fafc10ab117fc1051ccaacc49257ff4410ee1885277c826cecbe0dab133`; current-binary initcheck, racecheck and synccheck remain unverified. |
| Memory budgets and error paths | NOT VERIFIED | Four requested budgets, concurrent admission, OOM and cleanup have not been validated in this phase. |
| Production readiness | NOT VERIFIED | Numerical, semantic, safety, resource and regression gates remain open. |

## Current reproduction

```bash
cd /app/shuwen/neurx
make -B artifact/build/qwen35_native/qwen35_vision_chat
printf 'What is the dominant color? Answer with one word.\n' | \
  artifact/build/qwen35_native/qwen35_vision_chat --native-image \
  /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg 4 65536
python3 -m unittest discover -s test/native-construction -p 'test_qwen35_image_preprocess.py'
python3 -m unittest discover -s test/native-construction -p 'test_phase56_capture.py'
```

Smoke test: resize 288×192, grid 12×18; vision 3.5964 s, reported binding 8.5465 s, prefill 54.6449 s, first token from C++ start 67.2496 s, one generated token; reported tracked device bytes 12,143,819,552. These are single-run measurements, not isolated benchmarks or measured peak device memory. Raw output and hashes are in `artifact/acceptance/phase6/` locally. The capture unit test passed 1/1. The build is native C++/CUDA and the `--native-image` command does not invoke Python, PyTorch or Transformers.

## Prior evidence and limitations

[Phase 5.6.1](../../reports/phase5_6_1_native_vision_precision.md) supersedes older incomplete findings where its scope applies. It records 10 OCR cases at 65536 pixels (native and official 10/10 normalized semantic accuracy, with one token/string difference), official/native cross-injection and a single-sample same-input router tie investigation. A candidate router policy and attention precision variants were diagnostic, not established production fixes. No new broad numeric comparison or sanitizer pass is claimed here. The README was corrected to describe the existing native entry point as experimental.

Current-binary memcheck: `python3 scripts/run_cuda_sanitizer.py --tool memcheck -- artifact/build/qwen35_native/qwen35_vision_chat --native-image /app/shuwen/model/Qwen3.6-35B-A3B artifact/acceptance/qwen35_vision/red_card.jpg 4 65536`, with the same prompt as the smoke test on stdin. Exit 0, `ERROR SUMMARY: 0 errors`, output ` Red`; C++ first-token time under instrumentation 626.453 s. Raw local log: `artifact/acceptance/phase6/memcheck.log`. This checks one workload only and does not establish initcheck, racecheck or synccheck coverage.

## Continuation — 2026-12-15

Baseline HEAD `6b9d7c5df111f492402bcacd211f9680cf4b05f6`, clean tree; both requested commits are ancestors. At audit the 16,380 MiB GPU had 1,409 MiB in use by desktop processes and no prior sanitizer process remained. Driver 580.196.07, nvcc 12.0.140, Compute Sanitizer 2022.4.1. Binary and checkpoint configuration hashes matched the baseline; red fixture SHA256 `869281633443d17042a91baef38c9c03267d81eaa9f3ddc17328a9a23d7901e0`.

### Sanitizer: one red-image workload

| Tool | Status | Evidence |
|---|---|---|
| memcheck | PASS (limited) | Previous Phase 6 run, exit 0, 0 errors. |
| initcheck | PASS (limited) | Recovered exit 0 and `ERROR SUMMARY: 0 errors`, output ` Red`, log completed 10:45 +08. Prior PID and exact start time were not persisted. |
| racecheck | PASS (limited) | PID 107711, 10:47:41–10:52:43 +08; exit 0, 0 hazards, 0 errors, 0 warnings. |
| synccheck | PASS (limited) | PID 117961, 10:56:55–10:58:14 +08; exit 0, `ERROR SUMMARY: 0 errors`. |

All use the same red JPEG, 65536 pixel limit, prompt and four-token budget. New command, hashes, timestamps and logs are in `artifact/acceptance/phase6_continuation/{racecheck_red,synccheck_red}/`; recovered initcheck evidence is in `artifact/acceptance/phase6/`. Memcheck covers memory access errors, initcheck uninitialized device global memory accesses, racecheck supported shared-memory hazards, and synccheck supported synchronization misuse. These are instrument-specific and workload-limited results, not proof of general safety. OCR, photograph and error-path sanitizer coverage remain **NOT VERIFIED**.

### Official preprocessing comparison

Fourteen RGB or opaque RGBA PNG/JPEG inputs were compared at 65536 pixels with Transformers 5.3.0 `Qwen2VLImageProcessor` (slow processor), Pillow 12.1.1, NumPy 1.26.4. Native probe SHA256 `ea211c1b24668aa976fe522a808c6136a457cc101035f350722e0dc379be0713`. All fourteen had identical grid and tensor shape; eleven patch tensors were bitwise equal, including a deterministic 256×256 no-resize RGB and opaque RGBA pair. Three differed:

| Image | Max abs normalized | Relative L2 | Differing resized RGB channels | Max 8-bit RGB difference |
|---|---:|---:|---:|---:|
| red_card.jpg | 0.0078431368 | 0.000209978 | 102 | 1 |
| digits_png.png | 0.0078431368 | 0.0000279091 | 3 | 1 |
| zh_jpg.jpg | 0.0078431368 | 0.0000341521 | 3 | 1 |

First resized RGB differences were respectively `[33,58,1]`, `[83,267,0]`, and `[76,206,0]`. Native resize output was compared with Pillow bicubic output, establishing discrepancy by resized RGB; JPEG decode and resizing were not independently isolated, so the exact cause is **NOT VERIFIED**. The PNG discrepancy rules out a JPEG-only explanation. No threshold has been adopted to call the differences equivalent. Detailed metrics, hashes, scripts and probe sources are under `artifact/acceptance/phase6_continuation/preprocess/`. Fast processor, transparent alpha, other pixel budgets and comprehensive input coverage remain **NOT VERIFIED**.

### Pixel budgets and input errors

The same red image and one-word prompt were used with the current image binary, serially. Memory is sampled approximately once per second and can miss short peaks; RSS is resident memory, not total mapped checkpoint size.

| max pixels | Result | Resize; patches; visual tokens | C++ first-token s | Sampled process / total GPU peak MiB | Sampled RSS KiB |
|---:|---|---|---:|---:|---:|
| 32768 | PASS (rejection), exit 1: below checkpoint minimum | — | — | 0 / 1489 | 99324 |
| 65536 | PASS (single prior smoke), exit 0, ` Red` | 288×192; 216; 54 | 67.2496 | not sampled | not sampled |
| 131072 | PASS (one image), exit 0, ` Red` | 416×288; 468; 117 | 137.147 | 11704 / 13245 | 475560 |
| 262144 | PASS (one image), exit 0, ` Red` | 576×416; 936; 234 | 177.83 | 11704 / 13189 | 464256 |

The 32768 result is a deliberate rejection, not successful inference. Structured samples and full stderr are in `artifact/acceptance/phase6_continuation/budget_*.json`. The larger-budget samples are one run each and not a cold/warm or percentile benchmark. Workspace-specific peak, allocator reservations, OOM, cleanup and concurrency are **NOT VERIFIED**. Missing and deliberately truncated PNG inputs each exited 1 with explicit errors (`image file is empty or inaccessible` and `PNG header failed`), without generation; see `invalid_image_results.json`. These checks do not establish all error-path cleanup.

### Ten consecutive turns on one image

Current native binary, red JPEG, 65536 pixel cap and four generated tokens per turn; ten input lines were processed in one process (exit 0). Raw prompts, stdout, stderr, binary hash, HEAD and start/end times are in `artifact/acceptance/phase6_continuation/ten_turn/`. Responses, in order: `Red`, `Red`, `Red`, `White`, `Red`, `红色`, `4`, `The dominant color of`, `Yes`, `Red`. The eighth response reached the four-token budget and is **truncated**, so it is not a complete semantic success. Reported session token counts rose from 80 to 321; this is not an independent proof of cache correctness or isolation. This narrow test does not implement the requested varied-object sequence, image replacement, session reset, a fresh-session comparison, or independent visual/KV reuse verification. Overall requested multi-turn acceptance remains **NOT VERIFIED**.

**Decode isolation update:** `decode_probe.cpp` invokes the same native loader. All three discrepant images had zero pre-resize RGB mismatches against Pillow; combined with the resized-RGB comparison this localizes their first observed discrepancy to resizing. The precise weight quantization or rounding cause remains **NOT VERIFIED**. Evidence: `preprocess/decode_comparison.json`. Attempting `AutoImageProcessor(..., use_fast=True)` in `/home/shuwen/.venv` reported torchvision unavailable and fell back to the slow processor; it does not supply fast-processor evidence.

Preprocessing reproduction (the ten historical OCR fixtures must be present or regenerated with `artifact/acceptance/phase5_6_1/make_ocr_cases.py`, which uses the installed Noto font and Pillow):

```bash
cd /app/shuwen/neurx
p=artifact/acceptance/phase6_continuation/preprocess
c++ -std=c++17 -O2 test/native-construction/qwen36_native_image_probe.cpp src/runtime/model/qwen35_native_image.cpp -lpng -ljpeg -o "$p/native_image_probe"
c++ -std=c++17 -O2 "$p/resize_probe.cpp" src/runtime/model/qwen35_native_image.cpp -lpng -ljpeg -o "$p/resize_probe"
c++ -std=c++17 -O2 "$p/decode_probe.cpp" -lpng -ljpeg -o "$p/decode_probe"
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python "$p/compare.py" --output /tmp/phase6-preprocess-new.json
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python "$p/resize_compare.py" --output /tmp/phase6-resize-new.json
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python "$p/decode_compare.py" --output /tmp/phase6-decode-new.json
```

Output paths must be absent; compare scripts refuse to overwrite them. Fixture/font and library versions affect generated bytes and results; check the recorded hashes before comparing results. These diagnostics are not production dependencies.

### OCR memcheck

The current binary executed `text_card.jpg` with prompt `Read the text exactly as shown in the image.`, 65536 pixels, four-token limit. Full memcheck exited 0 and reported `ERROR SUMMARY: 0 errors`; output was `BLUE 42`, with four generated tokens reaching the limit, so normal EOS is not established. Command, fixture and binary hashes, PID, start/end times and full output are under `artifact/acceptance/phase6_continuation/memcheck_ocr/`. This expands memcheck to one OCR sample only; it does not extend the other sanitizer tools or establish broad OCR accuracy.

### Current readiness matrix

| Dimension | Status | Evidence or outstanding work |
|---|---|---|
| Native build and text | PASS (limited) | Fresh image binary and one text smoke test documented above. |
| Preprocessing | FAIL (bitwise equivalence) / NOT VERIFIED (formal tolerance and fast processor) | 3/14 slow-reference inputs differ at resize; no justified acceptance tolerance. |
| Vision and language numerics | NOT VERIFIED | Phase 5.6.1 provides scoped 27-layer and cross-injection studies, but full operator contracts, final logits and decode equivalence remain open; binary hashes differ from the historical study. |
| Semantic benchmark | NOT VERIFIED | No 60-sample benchmark or official-vs-native acceptance run. |
| Multiturn | NOT VERIFIED | Ten same-image turns ran, one truncated; replacement, reset, isolation and requested diverse scene sequence remain open. |
| Pixel budgets and errors | NOT VERIFIED | Three accepted budgets and a low-budget rejection have limited single-image evidence; allocation failures, concurrency, peak workspace and cleanup remain open. |
| CUDA safety | NOT VERIFIED (overall) | Four tools passed one red-image workload; OCR memcheck passed one workload, other modalities and error paths still need coverage. |
| Performance | NOT VERIFIED | Single-run timings only; warm/cold repetitions and component-level accounting absent. |
| Documentation | PASS (scope-limited) | README labels the image path experimental; this report preserves gaps. |
| Production readiness | NOT VERIFIED | Mandatory numerical, semantic, memory, session and performance gates are incomplete. |

### Photograph and error-path sanitizer checks

A real cat photograph (`cat.jpg`, SHA256 `a34ee05fe8cb1badd2d7ffbeec2257c79f3683bd3ea0aef2b4ec709e42878734`) was run with the current binary, 65536 pixel limit, prompt `What animal is shown? Answer with one word.`, four-token cap. The wrapper PID was 153026; 11:27:51–11:38:31 +08; exit 0, output ` cat`, `ERROR SUMMARY: 0 errors`. Full command, hashes, output and time are under `artifact/acceptance/phase6_continuation/memcheck_photo/`. **PASS (one photograph and memcheck only)**.

For missing and truncated PNG inputs, instrumented commands returned 255 with `Target application terminated before first instrumented API call`. Both programs emitted the expected image errors, but no CUDA instrumentation occurred. **NOT VERIFIED** as sanitizer coverage; their uninstrumented rejection results remain as above. Logs under `artifact/acceptance/phase6_continuation/memcheck_errors/`. Memory-allocation and cleanup error paths were not exercised. Racecheck/synccheck and initcheck have not been expanded to OCR or photographs.

The error-path wrapper PIDs were not captured; their start/end times and exact commands were recorded. The corrupted fixture consists of the PNG signature followed by ASCII `truncated`, and can be reproduced with `printf '\211PNG\r\n\032\ntruncated' > artifact/acceptance/phase6_continuation/corrupt.png` in a fresh evidence directory.
