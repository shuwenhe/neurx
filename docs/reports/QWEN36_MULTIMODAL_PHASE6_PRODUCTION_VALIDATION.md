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
