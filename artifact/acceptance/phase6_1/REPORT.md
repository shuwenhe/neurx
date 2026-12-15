# Qwen3.6 Multimodal Phase 6.1 — correctness and runtime reliability

Status: **NOT VERIFIED** for production. This report records scoped work and outstanding acceptance, not completion of Phase 6.1.

## Baseline

2026-12-15, branch `main`, initial HEAD `ee879882`; initial working tree clean. GPU RTX 4060 Ti 16380 MiB, driver 580.196.07 (driver-reported CUDA 13.0), nvcc 12.0.140. No prior model or sanitizer process was running; desktop GPU processes remained active. `/app` had 363 GiB free. Previous image binary SHA256 `39a3e73af99b33dbf573b234d4fae3e1ce8c20a829f01d8bc31e3740973282bf`; model `config.json` SHA256 `93a4693fa9d8392fbfccd4b3c9873f4bfdcb14fdede978b123d07d19675efe99`. Hashing configuration is not a full checkpoint integrity test. Phase 6 evidence remains in [the previous report](QWEN36_MULTIMODAL_PHASE6_PRODUCTION_VALIDATION.md) and applies only to its binaries and workloads.

## Native resize

Changed `src/runtime/model/qwen35_native_image.cpp`: bicubic weights use 22-bit fixed-point quantization, integer accumulation with half-unit bias and saturation after each axis; coefficient coordinate calculation uses reciprocal multiplication. This follows the reference 8-bit processing sequence in [Pillow 12.1.1 Resample.c](https://github.com/python-pillow/Pillow/blob/12.1.1/src/libImaging/Resample.c). It does not invoke Pillow in the production path. The two arithmetic changes were made together; their separate causal contributions have not been isolated.

Added `test/native-construction/test_phase61_resize_reference.py` comparing actual native resized RGB against Pillow on a real JPEG and deterministic solid, gradient, checkerboard, pulse, and odd-sized PNG inputs. Before the fix, the red image had 102 differing channels and the checkerboard 12420; after the fix both test cases passed, including all five synthetic subcases. Existing `test_qwen35_image_preprocess.py` (3 tests) and `test_phase56_image_observer.py` (1 test) passed. One red image CPU run with ASan, UBSan and `detect_leaks=1` exited 0 without diagnostics; this does not cover all image/error paths.

Fourteen Phase 6 JPEG/PNG inputs were re-compared with the official slow processor (Transformers 5.3.0, Pillow 12.1.1, NumPy 1.26.4), at the original 65536-pixel configuration. **PASS (14 fixed inputs only):** all grids and patch tensors matched exactly, max absolute and relative L2 error zero; before the fix 11 were exact and three had max absolute error 0.0078431368. Per-image shape, dtype, hashes, error metrics and indices: `artifact/acceptance/phase6_1/resize/comparison_final.json`. First-difference reconstructed weight/pixel traces: `trace_first_difference_v2.json`; its float replay matches the old observed result for two cases, but for red it reports 254 while the recorded old binary produced 255, so it is not an actual old-operator trace and does not establish the precise first red divergence. The 14-image result does not prove full input-domain equivalence or fast-processor equivalence.

Build from final source:

```bash
make QWEN35_NATIVE_DIR=artifact/build/qwen35_phase61_final artifact/build/qwen35_phase61_final/qwen35_vision_chat
```

Full command/output in `artifact/acceptance/phase6_1/resize/build_final.log`; executable SHA256 `9015ec050861a7d18d6c6680e8f9bff740f2069f06abb1fcb78f2f5fa86928bb`. The historical binary was not overwritten. Earlier new-source binary `ba38ad8611fff6cf74e8be7e40c83569f7b30d01a8dfe5521f0cf7f1bd6ca93f` executed red and OCR questions with outputs ` Red` and `BLUE 42`; OCR used all four allowed tokens, so EOS is not established. Final-binary tests are recorded separately under `resize/final_gpu/`.

Reference comparison reproduction:

```bash
c++ -std=c++17 -O2 test/native-construction/qwen36_native_image_probe.cpp src/runtime/model/qwen35_native_image.cpp -lpng -ljpeg -o artifact/acceptance/phase6_continuation/preprocess/native_image_probe
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python artifact/acceptance/phase6_continuation/preprocess/compare.py --output /tmp/phase61-new-comparison.json
OPENBLAS_NUM_THREADS=1 /home/shuwen/.venv/bin/python -m unittest discover -s test/native-construction -p test_phase61_resize_reference.py
```

The comparison expects existing Phase 5.6.1 OCR fixtures; source, font and reference versions must match recorded image hashes. Output must not already exist.

## Session audit and remaining matrix

Code audit: `Qwen35ModelSession::reset` calls every layer reset and clears multimodal position flags; full attention sets valid cache length to zero, while DeltaNet reset clears state/history. This is not an isolation test. At the start of this phase the image CLI had no `/image`, `/reset`, `/status`, `/help`, or `/exit`; the requested transactional replacement, text-after-reset, resource diagnostics and five-group comparisons remain unimplemented or unverified. The installed `/home/shuwen/.venv` cannot load torchvision and `use_fast=True` falls back to slow; the system Python has no torch. No fast comparison has been claimed.

| Acceptance dimension | Status | Scope or missing evidence |
|---|---|---|
| Native Preprocessing | NOT VERIFIED | 14 fixed slow-reference cases match; transparency and full domain untested. |
| Official Fast Alignment | BLOCKED | No working fast reference in inspected environments. |
| Official Slow Alignment | PASS (limited) | 14 specified patch arrays match exactly. |
| Vision Numerical Accuracy | NOT VERIFIED | Phase 5.6.1 has limited layer experiments; no final acceptance for current binary. |
| Language Numerical Accuracy | NOT VERIFIED | Full current-binary multimodal logits/decode gates missing. |
| OCR Accuracy | NOT VERIFIED | Two smoke samples do not establish benchmark accuracy. |
| 60-Sample Benchmark | NOT COVERED | Dataset and run not completed. |
| Image Replacement | PASS (limited) / NOT VERIFIED (full isolation) | Red-to-blue and failed-file preservation passed; state-level and fault-injection gates remain open. |
| Session Reset | PASS (limited) / NOT VERIFIED (full isolation) | `/reset` added; three scoped GPU tests passed, state comparisons remain open. |
| KV Cache Isolation | NOT VERIFIED | No required fresh-versus-replacement comparison. |
| Recurrent State Isolation | NOT VERIFIED | No required state comparison. |
| Vision Embedding Reuse | NOT VERIFIED | Earlier ten same-image turns did not directly measure required counters. |
| CUDA Memory Safety | NOT VERIFIED | Phase 6 sanitizer evidence belongs to old binary; final binary not yet covered. |
| CPU Memory Safety | NOT VERIFIED | ASan/UBSan/leak check covered one normal red image only. |
| Allocation Failure Recovery | NOT COVERED | Required fault injection not implemented. |
| Resource Lifecycle | NOT VERIFIED | 20 replacement/reset cycles and resource telemetry absent. |
| Performance Benchmark | NOT COVERED | Required controlled repetitions not run. |
| Production Readiness | NOT VERIFIED | Required correctness, session, safety and benchmark gates remain open. |

Final binary `9015ec...28bb` GPU smoke: red returned ` Red`, exit 0; OCR returned `BLUE 42`, exit 0, four generated tokens at limit. `resize/final_gpu/` records actual output, stderr and exit codes. Neither result establishes formal semantic accuracy. Final-binary memcheck with `--leak-check full` is a separate run; its result must be read from its completed log before classification.

Additional resize regression: after expanding the test to include the tracked OCR JPEG, a locally available real cat photo and extra upsample/odd-aspect-ratio synthetic inputs, the final source passed 4/4 tests (including seven synthetic subcases); the photo test is skipped when its local fixture is absent. `resize/exact_summary.json` records zero mismatch count and ratio, metrics and indices for each of the 14 exact patch comparisons. Fast reference setup: `/home/shuwen/.venv` has torch `2.13.0+cpu`, Transformers 5.3.0 and Pillow 12.1.1, but no torchvision; no torchvision wheel was found in the inspected pip cache. A read-only PyPI version query failed with an SSL EOF, so no package was installed and fast alignment remains blocked in this environment.

Final binary CUDA memcheck (`--leak-check full`): one red-image question, 65536 pixels, four-token cap; exit 0, output ` Red`, `ERROR SUMMARY: 0 errors`, `LEAK SUMMARY: 0 bytes leaked in 0 allocations`. Complete command, PID, start/end, executable/image hashes and log are in `artifact/acceptance/phase6_1/sanitizer/red_memcheck/`. This proves only that instrumented workload; it does not establish safety across inputs or replacement/reset paths.

**Historical operator trace:** an isolated, instrumented copy of `qwen35_native_image.cpp` from `ee879882` reproduced the saved pre-change red RGB output byte-for-byte. For the first red mismatch `[33,58,1]`, old horizontal input row 82, source x 126–133 had values `[254,255,254,255,254,255,254,255]`; actual old double accumulation was `254.5` and rounded to 255, whereas the 22-bit fixed replay's biased accumulator `1069547011` yields 254. The old vertical stage then produced 255, while the fixed and Pillow result was 254. For the first digits and Chinese JPEG mismatches, actual old vertical accumulations were `203.50000000000011` and `254.50004437125926`, yielding 204 and 255; fixed and Pillow yielded 203 and 254. Full horizontal/vertical source values and weights are in `resize/old_trace/{red,digits,zh}.trace`; the fixed coefficients and simulated stages are in `trace_first_difference_v2.json`. The red replay of the *old* floating path did not reproduce the actual horizontal tie, so the instrumented C++ observations take precedence. These are three fixed pixels, not a general proof for all inputs.

Additional CPU `-fsanitize=address,undefined` runs with `ASAN_OPTIONS=detect_leaks=1:halt_on_error=1` and `UBSAN_OPTIONS=halt_on_error=1`: OCR JPEG, numeric PNG and cat JPEG each exited 0; deliberately truncated PNG exited 1 with `PNG header failed`. No sanitizer diagnostics appeared in these four logs, under `artifact/acceptance/phase6_1/sanitizer/cpu_resize/`. These four cases plus the earlier red image do not cover fault injection or all resource lifetimes.

Session audit continuation: existing `test/native-construction/qwen36_conversation_framing_test.cpp` was built with `c++ -std=c++17 -O2` and exited 0; it covers conversation token framing and `Qwen35Conversation::reset` with a small fake encoder only. It does not instantiate the model, reset KV/recurrent GPU state, implement CLI commands or establish cross-image isolation. `session/conversation_cpu.exit` records the result.

Final-binary red image sanitizer continuation: `initcheck` exit 0 / 0 errors, `racecheck` exit 0 / 0 hazards and warnings, and `synccheck` exit 0 / 0 errors. Full commands, PID, timestamps, hashes and logs are under `artifact/acceptance/phase6_1/sanitizer/remaining/`. Together with the red memcheck these cover only the one red image and generation configuration; they do not cover replacement/reset, other inputs or allocation failure. The optional current-source CPU official-position regression was not run: automatic permission review timed out twice. Historical Phase 5.6 position evidence retains its original scope.


## Partial session reset implementation

`backend/platform/cuda/qwen35_vision_chat.cpp` now accepts `/reset`: it invokes model and conversation resets, discards visual embeddings, and uses text-only prefill for the next question. It emits `session_reset` on stderr. Reset after a generated turn reports that turn's TTFT instead of process-start elapsed time. With capture enabled, reset emits `capture_disabled_after_reset` and does not write later sessions into the same capture directory; multi-session capture remains unsupported. `/image`, `/status`, `/help`, `/exit`, transactional replacement and complete instrumentation remain unimplemented.

The old binary failed the new test because `/reset` was treated as text. Final reset binary `artifact/build/qwen35_phase61_reset_capture/qwen35_vision_chat`, SHA256 `5e623a888228cdfc755a7da3417bb04706670ee1432f0c448a8206923e4c0ce3`, was built by `make QWEN35_NATIVE_DIR=artifact/build/qwen35_phase61_reset_capture artifact/build/qwen35_phase61_reset_capture/qwen35_vision_chat`. Three GPU tests passed in 240.556 s: reset before text; image question followed by reset compared with a fresh text output; and reset with capture enabled without overwriting the first session. Reproduce with `NEURX_PHASE61_BINARY=/app/shuwen/neurx/artifact/build/qwen35_phase61_reset_capture/qwen35_vision_chat /home/shuwen/.venv/bin/python -m unittest discover -s test/native-construction -p test_phase61_session_reset.py`. Results are in `artifact/acceptance/phase6_1/session/reset_capture_test.*`. The earlier candidate transcript `Red`, reset, `4` used a different binary.

These tests compare text output only, not full logits, image masks, KV contents, recurrent/conv state or cross-image replacement. Earlier four CUDA sanitizer passes used binary `9015ec...28bb`, not this reset binary, and do not establish reset-path safety. Production readiness remains **NOT VERIFIED**.

## Concurrent repository change and reset memcheck

During this work, an external commit `5d9a57b83921400fac5339ed3f891f011127ccb5` removed the `docs/` directory, including the report's requested original path. That change was preserved. The previous report content is also available in Git at `046f5635:docs/reports/QWEN36_MULTIMODAL_PHASE6_1_CORRECTNESS.md`; this continuation is saved under the existing `reports/` directory. Historical links to `docs/` may not resolve in the current checkout.

Reset binary `5e623a888228cdfc755a7da3417bb04706670ee1432f0c448a8206923e4c0ce3` was run through `compute-sanitizer --tool memcheck --leak-check full`: red image question → `/reset` → text question. It exited 0, output `Red` and `4`, `ERROR SUMMARY: 0 errors` and `LEAK SUMMARY: 0 bytes leaked in 0 allocations`. Full command, executable and image hashes, PID, start/end and output are in `artifact/acceptance/phase6_1/sanitizer/reset_memcheck/`. This is one normal reset path, not fault injection, concurrent sessions, image replacement, or proof of general resource safety. Initcheck, racecheck and synccheck on this reset binary remain **NOT VERIFIED**.

Reset binary `5e623a...4c0ce3` sanitizer continuation on the same red question → reset → text question: initcheck exited 0 and reported 0 errors; racecheck exited 0 and reported 0 hazards and warnings; synccheck exited 0 and reported 0 errors. Commands, hashes, PIDs, start/end times and logs are under `artifact/acceptance/phase6_1/sanitizer/reset_remaining/`. Combined with reset memcheck, these are limited to one ordinary reset sequence and do not establish allocation-failure, concurrency or image-replacement safety.

## Concurrent changes and image replacement continuation

External commit `1a9b6b1c` removed `reports/` while work was in progress and incorporated the then-current image replacement candidate. Earlier external commit `5d9a57b8` had removed `docs/`. These deletions were preserved; this continuation is stored in `artifact/acceptance/phase6_1/REPORT.md` rather than recreating either directory. Previous reports remain available in Git history, including `107f0b01:reports/phase6_1_multimodal_correctness.md`. Some historical relative links no longer resolve in this checkout.

`/image <path>` now decodes and encodes the candidate image before resetting the model/conversation and swapping embeddings. Candidate preparation exceptions report `image_load_error` and leave the prior session untouched; errors during the subsequent model reset are not claimed recoverable. In the current implementation replacement is explicitly rejected with `image_load_error` if diagnostic capture is enabled, rather than overwriting previous capture files. LLM model/session remains resident; visual weights are read for each new encoding. `/status`, `/help`, `/exit`, requested detailed counters, multi-session diagnostic capture, fault injection and complete state-isolation checks remain unimplemented or unverified.

Replacement binary `artifact/build/qwen35_phase61_replace/qwen35_vision_chat`, SHA256 `afac4f6a5d8c48f380d4a8d73faccc931637a264140068b375ca8f0114947067`. Before implementation, two replacement GPU tests failed because `/image` was interpreted as text (`session/image_replace_before.log`). After implementation both passed in 231.421 seconds (`session/image_replace_after.log`): missing-image error followed by a red response, and red-to-blue replacement with corresponding responses. Three existing reset tests passed on this binary in 248.289 seconds (`session/replace_reset_regression.log`). OCR smoke output `BLUE 42`, exit 0, reached four-token limit; cat photo output `cat`, exit 0. Full command output and image hashes are in `session/replace_smoke/`.

These are limited semantic and error-path samples, not the required fresh-vs-replacement logits, KV/recurrent state or five-group comparisons. The missing-file test does not validate all decode, encoder, CUDA-allocation or reset failures; diagnostic-enabled replacement is not implemented. None of the previous sanitizer results applies to this new binary. Production readiness remains **NOT VERIFIED**.

Historical resize trace reproduction: `python3 artifact/acceptance/phase6_1/resize/old_trace/reproduce.py /tmp/neurx61_trace_reproduce` requires a new output directory and the referenced fixtures and Git object. A rerun produced byte-identical red, digits and Chinese C++ trace logs on this machine.


## CLI control commands and current candidate

`/help` and `/exit` now act as control commands. Unknown slash commands, including the not-yet-instrumented `/status`, emit `unsupported_command` rather than silently invoking the model. `/help` lists only implemented commands. Runtime metrics required for `/status` are still **NOT COVERED**, and no estimates are presented as measurements. Replacement under diagnostic capture remains explicitly unavailable.

Candidate `artifact/build/qwen35_phase61_cli/qwen35_vision_chat` SHA256 `e3676c1bed0793d9bcb64ed0302055f1a8d5d1a4dce9ae273d8b33061fc51374`, built with `make QWEN35_NATIVE_DIR=artifact/build/qwen35_phase61_cli artifact/build/qwen35_phase61_cli/qwen35_vision_chat`. On this exact binary: command tests 2/2, red-to-blue/missing-image tests 2/2 and reset tests 3/3 passed. Logs and exit codes: `session/cli_{chat_commands,image_replace,session_reset}.*`. Before command implementation the test failed because `/help` was treated as a prompt; after `/help` and `/exit` were added, `/status` still failed its explicit-unsupported test before the guard was added. This does not constitute state-level isolation, complete CLI status, allocation-failure recovery or production readiness.

## Partial semantic fixture set — no benchmark result

Prepared 35 **unique synthetic** images before any inference: 10 color/geometry, 15 OCR (English, digits and Chinese) and 10 aspect-ratio/size cases. `scripts/qwen36_phase61_semantic_fixtures.py` writes a new directory only, fixes prompts, acceptable answers, greedy decoding, 65536-pixel cap, 64-token cap, image dimensions and SHA256 in its manifest, and records the font hash and Pillow version. The generator test checks counts, uniqueness, recorded file hashes and refusal to overwrite. The frozen manifest is `artifact/acceptance/phase6_1/semantic_60/synthetic_35/manifest.json`; generated image files are local artifacts, not committed. Reproduce with the same Pillow and font versions using `/home/shuwen/.venv/bin/python scripts/qwen36_phase61_semantic_fixtures.py /tmp/neurx61_synthetic_35` and compare image hashes.

Status remains **INCOMPLETE**: 15 independent real-object photographs and 10 complex scenes have not been curated or labeled. No inference, scoring, CER, accuracy, truncation or official-reference comparison has been performed on this set. These 35 images are not a 60-sample benchmark and do not establish semantic acceptance.

A standalone scorer, `scripts/qwen36_phase61_semantic_score.py`, was added with tests. It rejects duplicate/unknown IDs, retains missing and erroneous rows, distinguishes raw exact and strip/casefold matches, marks truncation unsuccessful, and calculates OCR CER and applicable ASCII WER for naturally completed outputs. It requires an explicit observed `finish_reason` and does not execute or replace inference. At that point the image CLI did not emit an explicit finish reason; the later implementation and tests are recorded below. With the frozen 35-sample incomplete manifest and an empty result list, it reports `INCOMPLETE_DATASET`, 35 missing, and no overall accuracy. The unit cases use synthetic result objects only and are not model results.

The first pre-command GPU test itself errored during Python UTF-8 decoding of generated bytes; it was not treated as the required behavioral failure. After the test was changed to replace invalid bytes for inspection, the rerun failed the expected missing-help assertion. Both logs and exit statuses are retained under `session/commands_before*`. The source and cause of the invalid generated bytes were not isolated in this work and remain **NOT VERIFIED**.

Candidate CLI binary `e3676c...51374`: full `compute-sanitizer --tool memcheck --leak-check full` on deterministic red image → `/image` blue → blue question → `/exit` exited 0, produced `red` and `blue`, reported `ERROR SUMMARY: 0 errors` and `LEAK SUMMARY: 0 bytes leaked in 0 allocations`. Command, prompts, input and binary SHA256, PID, times and full output are in `sanitizer/replace_memcheck/`. This is one successful replacement, not a failure-injection, repeated-switch or cross-session state audit. Other sanitizer tools on this new CLI binary remain **NOT VERIFIED**. The two fixture PNGs are generated as 256×256 RGB solid colors and their hashes are recorded.


## Explicit generation finish reason and benchmark harness

The image CLI now emits `finish_reason=eos` only after observing an EOS token, and `finish_reason=truncated` when the generation limit is reached before observing EOS. It does not infer EOS from an apparently complete answer. The new-source binary `artifact/build/qwen35_phase61_finish/qwen35_vision_chat`, SHA256 `3b750cda3c36de717ce0485421e34a65b7e4c1f681e418774564028b372b9c6e`, was built with `make QWEN35_NATIVE_DIR=artifact/build/qwen35_phase61_finish artifact/build/qwen35_phase61_finish/qwen35_vision_chat`. Before the change both GPU finish-reason tests failed because no reason was reported; afterwards both passed. On this exact binary command tests 2/2, image replacement tests 2/2 and reset tests 3/3 passed. Full test logs and exit codes are in `session/finish_*.{log,exit}`. Previous CUDA sanitizer results apply to binary `e3676c...51374`, not this binary.

`scripts/qwen36_phase61_semantic_run.py` is an offline harness invoking the native CLI. It checks a complete 60-sample manifest, category counts, unique image hashes, frozen fields, actual file hashes and dimensions before creating an output directory or launching inference. It records command, PID, stdout/stderr, observed finish reason, token count, timing, sampled GPU/RSS peaks, manifest/binary/model-config hashes, Git status and environment metadata. Telemetry is sampled and may miss peaks; invalid UTF-8 output retains hexadecimal bytes and is not silently scored. `test_phase61_semantic_runner.py` has seven CPU tests using deterministic stubs and fixtures; these are harness tests, not model benchmark results. A single non-benchmark red image run through `run_sample` returned `Red`, EOS and one token; its complete observation is `session/runner_smoke.json`. The partial 35-sample manifest is explicitly refused by the formal runner, and no semantic benchmark scores are claimed.

The existing CPU image-position construction test (`qwen35_image_positions_test.cpp` linked with `qwen35_image_positions.cpp`, `-O2 -Wall -Wextra -Werror`) exited 0; its empty stdout and exit code are under `session/positions_cpu.*`. This is an independent component regression, not the separate official-reference position test whose permission review timed out, and it does not establish full MRoPE or session-isolation correctness.

Benchmark safeguards were strengthened before any benchmark inference: both scorer and runner reject unimplemented normalization rules rather than silently applying a different rule. The runner refuses anything other than a `COMPLETE` manifest with exactly 60 entries in the required 10/15/15/10/10 categories, 60 unique SHA256 values, frozen prompts/answers/parameters, and matching file hashes and actual dimensions. Tests additionally cover missing telemetry without abandoning a child, malformed UTF-8, duplicate IDs, duplicate hashes, absent samples, truncation and unsupported normalization. Final CPU results: runner 7/7, scorer 4/4. These safeguards do not verify human labels or detect visually duplicated images saved with different hashes; no formal 60-sample inference has been run.

The scorer independently validates the declared complete set's exact category distribution and 60 distinct lowercase SHA256 values; a regression test first demonstrated acceptance of duplicate hashes and now rejects them. Combined semantic fixture, runner and scorer CPU tests: 13/13 passed. These validations do not replace inspection of labels or an inference benchmark.

Final binary `3b750c...b9c6e` memcheck attempt is recorded in `sanitizer/final_replace_memcheck/`: exit 1, before inference, because GPU memory admission was rejected; GPU usage observed immediately afterwards was 12750 MiB. The sanitizer reported no errors or leaks for this aborted startup, which is not a successful inference safety test. Earlier binary `e3676c...51374` passed the replacement memcheck as stated above, but the final binary remains NOT VERIFIED for CUDA inference safety.

## Final acceptance continuation

At continuation start HEAD was `84a46180`, clean `main`, final executable SHA256 `3b750cda3c36de717ce0485421e34a65b7e4c1f681e418774564028b372b9c6e`; available CPU memory 23 GiB, disk 362 GiB. GPU was occupied by an already-running final-binary sanitizer job, which was allowed to finish.

The explicitly approved retry `/home/shuwen/.venv/bin/python -m unittest discover -v -s test/native-construction -p test_phase56_position_official.py` exited 0, one test, matching official Transformers BF16 visual position interpolation for 10x22, 16x16 and 20x40 grids with real checkpoint weights; output `numerical/official_position_retry/output.log`. This is visual embedding interpolation, not MRoPE.

Independent MRoPE CPU reference command `/home/shuwen/.venv/bin/python -m unittest discover -v -s test/native-construction -p test_phase61_mrope_official.py` exited 0. The test compiles the real `qwen35_image_positions.cpp`, invokes Transformers 5.3.0 `Qwen3_5MoeModel.get_rope_index` with independently constructed single-image input, and checks all three integer position axes, token count and position delta for grids 4x6, 16x16, 10x22 and 20x40. First difference would report coordinates and values. It checks the mathematical offset inferred from prefill positions, not actual decoder execution, replacement, resets, or multi-turn sessions. Output: `numerical/official_position_retry/mrope.log`.

The previously running final-binary memcheck at `sanitizer/finish_replace_memcheck/` finished exit 0. Command, hashes, start/end, output and prompt are in that directory. Red→blue replacement returned red and blue, EOS on both, 0 errors and 0 leaked bytes; this validates this one path only. Other requested final-binary memcheck scenarios, initcheck, racecheck and synccheck remain NOT VERIFIED. The separate rejected admission attempt recorded above is unaffected.

A distinct `synthetic_35` runner/scorer profile validates exactly 10 geometry, 15 OCR and 10 special-size entries with unique IDs and SHA256 values. `full_60` remains the default with its original strict checks. Runner supports resume with manifest, binary, model configuration/index and dataset identity verification; per-sample output is atomically saved. Weight shard contents are not hashed on resume. CPU semantic tests: 16/16 passed; simulated scorer examples are not model accuracy. Three-image real-model smoke is in progress under `semantic_35/smoke/`.

Three independent-process native-model smoke inputs completed: color `red`, OCR `HELLO`, special-size `Red`, all EOS and 3/3 normalized matches. This is smoke evidence, not a 35-sample score. Per-run raw outputs, prompts, telemetry, hashes and UTF-8 JSONL are in `semantic_35/smoke/`; synthetic fixture manifest SHA256 is `bd3b72f2d4e6a74a2718e3ba91adef023d20948f6130a91f2dfd62abf3a6081e`.

The 35-image run uses the unchanged final executable, the frozen manifest, one fresh model process per sample and writes each completed sample under `semantic_35/run/` plus incremental `results.jsonl`; progress output is `semantic_35/full_run.log`. The runner records source HEAD `38620c96` and executable/model-config/index hashes in `run_metadata.json`. Completion requires all 35 actual results; do not interpret the in-progress outputs as a complete benchmark. `/status`, state-level isolation, failure injection, other sanitizer scenarios, licensed 25-photo curation and complete production acceptance remain open. No production runtime source was changed in this continuation.
