# P0.4 final status — PARTIAL acceptance

| Capability | Status |
|---|---|
| Checkpoint-specific model manifest and loader | PASS scoped: all 844 named roles validated, mmap binding, one malformed-shape rejection; semantic provenance and corruption coverage remain PARTIAL. |
| Full 47-layer CPU forward | PASS scoped: actual token IDs 0 and 1 execute with finite results, final normalization and 154880 logits. |
| Selected numeric verification | PARTIAL: independent float64 checks layers 0,1,23,46, final norm and seven logits per position; no independent full-model parity. |
| Incremental cache and repeat | PARTIAL: two positions, context rejection, reset and one bit-identical repeat; longer contexts, concurrency, failure matrix and sustained memory stability not established. |
| Performance | PARTIAL: one trace-enabled and one three-forward CPU run; attention/MoE breakdown and steady-state not measured. |
| Qwen regressions | PASS scoped: 11 existing CPU metadata tests, not full inference. |
| Tokenizer, sampling, generated text, serving | NOT TESTED / not implemented. |
| CUDA Runtime Safety | BLOCKED, unchanged; no new GPU code or external inference runtime. |

The full path is a native CPU model class and test probes; it is not wired into the production gateway or build targets. Model must outlive sessions, checkpoint mapping must remain immutable, and callers must serialize each session. Exact publisher-version normalization and conversion parity are unresolved, so the result does not claim full-model semantic equivalence or production readiness. See related reports for exact commands, outputs and evidence.
