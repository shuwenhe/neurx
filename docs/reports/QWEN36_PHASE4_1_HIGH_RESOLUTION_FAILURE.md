# Qwen3.6 Phase 4.1 High-Resolution Failure

## Status

**Root cause: NOT CONFIRMED. Production fix: NOT APPLIED. Production readiness: NOT READY.**

## Stable reproduction

- The 55-visual-token case (`352x160`, 220 patches) ran twice and returned `blue42` both times.
- The 200-visual-token default case (`640x320`, 800 patches) ran twice and returned `DRT` both times.
- Both runs used the same image, checkpoint, prompt, binary and greedy decoding.
- The original image SHA-256 is `05f6d0f407ce1485b7cb5258c54a0e7bbc00c37de62a824b6f615a60b619d434`.

## Isolated evidence

1. Native C++ and Pillow at `640x320` produced byte-identical patch tensors: 800 patches, 1,228,800 elements, max abs 0, mismatch count 0.
2. Legacy Pillow patch replay returned `DRT`; native patch replay also returned `DRT`.
3. Production multimodal prefill injected all 200 visual tokens. The four chunks had zero embedding mismatch; all 409600 merger elements were injected.
4. Fixed-Merger replay returned `DRT` at 200 tokens and `blue42` at 55 tokens.
5. The original 200-token prefill logits and fixed-Merger replay logits were byte-identical: 248320 elements, SHA-256 `e37b15b2d1eea3b3a5ac1aab035fca30896181c4c938ecdedb0b93b3a0a86486`, max abs 0.
6. Chunk sizes 16, 32, 64, 128 and 221 all returned the identical 200-token replay logits and `DRT`.
7. The 800-patch vision probe completed all 27 layers and produced 200 x 2048 finite elements. Merger SHA-256 is `52dc11b42083782e56c5785e867b20d22ebe05fb0bb07532b9e9cc3a41f0e297`.
8. The analytical MRoPE CUDA test passed; a real-checkpoint MRoPE probe reported max_abs_error 0.0.
9. The fixed text baseline returned exact IDs `[40098,16731,31039,369]`, with exit 0 and zero nonfinite logits.

## Sanitizers

- Full image-QA memcheck: PASS, exit 0, `ERROR SUMMARY: 0 errors`, elapsed 742.669 s.
- Full image-QA initcheck: FAIL, exit 1, but `ERROR SUMMARY: 0 errors`; the application exited because `mrope GPU memory admission rejected`.

## Blocked conclusion

The native resize, 200-token embedding injection, multimodal chunking, KV/DeltaNet replay continuity and checked MRoPE formula have no confirmed defect in the measured paths. The difference remains between 55 and 200 production visual features/positioned inference. A specific source-level defect and minimal root-cause proof are not yet established, so no production code was changed.
