# P0.3.2 status — PARTIAL

| Capability | Status |
|---|---|
| Multi-token MLA | PARTIAL: two positions of actual layer 0 and layer 1 agree with independent expanded float64 math; configuration/version parity and broad coverage unresolved. |
| Position encoding | PARTIAL: unscaled interleaved RoPE, synthetic 0/1/long and real 0/1 checked; other modes unimplemented. |
| KV cache | PARTIAL: explicit per-layer/sequence object, ordered append, capacity, reset and rollback, scoped isolation tests; no concurrency guarantees or global memory budget. |
| Full prefix vs incremental | PARTIAL: separate float64 expanded full-prefix calculation compared with incremental CPU path over two positions for both real layers. |
| Dense layer 0 / MoE layer 1 | PARTIAL: actual checkpoint weights, two positions, per-intermediate checks. Inputs are embedding rows, not a multi-layer model execution. |
| Repeated execution / Qwen regression | PASS scoped: identical real layer-1 traces; 11 Qwen CPU metadata tests and old single-token/MoE fixtures passed. |
| Full-model generation | NOT TESTED / not implemented. |
| GPU runtime safety | BLOCKED; no GPU execution or safety remediation this increment. |

No external inference engine was used. Existing production binaries and unrelated Qwen sources were not modified. A separate batched prefill interface, reusable workspaces, long-context validation, complete version-specific checkpoint parity and runtime integration remain outstanding. See detailed reports for commands and limitations.
