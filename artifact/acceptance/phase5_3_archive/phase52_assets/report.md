# NeurX Phase 5.2 work record

Snapshot during execution, 2026-12-10 Asia/Shanghai. Statuses apply only to the scope stated below.

- PASS: main HEAD ab7f6a13f18b71a23ec153cfeea2ca4246640b33; pre-existing two worktree changes retained and extended.
- PASS: original Phase 5.1 job no longer runs, 17 cases recorded; archive qwen36_phase51 and SHA256SUMS under /tmp/neurx_phase52_archive. The original process exit code was not observed.
- PASS: six colors, 6/6, and five OCR saved strings, 5/5; legacy runner stripped raw output before storing it, so strict raw match is unknowable.
- BLOCKED: photo acceptance: original six outputs each hit 32-token limit. Original dog species is ambiguous; original fruit is artwork. New golden retriever photo correctly identified object, one animal and foreground/background relationship across three turns; each hit 64-token limit.
- PASS: isolated official CPU environment at /tmp/neurx_phase52_reference; requirements recorded in reference_requirements.txt. 333 vision checkpoint tensors loaded; 27 layers and merger outputs exported with no nonfinite values.
- PASS (fixed sample only): JPEG decode 640x320x3 agrees exactly between native and PIL. Native vs official processor patches [220,1536] have maximum absolute error 0.00784313678741455, mean 1.2537373798047405e-6, relative L2 9.988938845783233e-5, first difference [51,79]. Resize is the first confirmed difference.
- BLOCKED: Full encoder and merger parity: native and official same-input stage metrics in vision_stage_comparison.json; layer 26 rel L2 0.0280037, merger rel L2 0.0308817. Same-input layer 26 isolated rel L2 0.00183213. No acceptance tolerance or cause of historical OCR failure has been established.
- PASS (fixed layout only): Native and official M-RoPE position IDs agree exactly for four single-image layouts, grids 10x22, 16x16, 12x18, and 26x38; rotation and language model inputs remain unverified.
- BLOCKED: Performance. 65536 and 131072 max pixels each have one new-process first turn and two same-session turns; high max-pixels 262144 first attempt exited 1 with GPU memory admission rejected; retry completed three turns with first-token 207.483 s, 24.9618 s, 23.6906 s. Files perf_*.json retain full data; no independent cold-start triplicates.
- PASS: full red-image QA memcheck, output red, exit 0, 0 errors, elapsed 757.03 s. Compute Sanitizer 2022.4.1; max-new-tokens 4, timeout 1200 s. Logs memcheck.log and memcheck.time. Peak sampling began ~2 minutes after launch and therefore is incomplete; sampled total 13390 MiB, process 11822 MiB.
- BLOCKED: full-image initcheck: exit 1 after 365.50 s; 0 reported sanitizer errors but target failed mrope GPU memory admission before completing QA. Baseline 1249 MiB; sampled total peak 15711 MiB and target peak 13644 MiB, sampling began after launch. Logs initcheck.log and initcheck.time.
- NOT RUN: independent full LM logits and visual injection.
- BLOCKED: remaining photo suite running; final status pending.
