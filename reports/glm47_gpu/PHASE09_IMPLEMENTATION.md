# Phase 0.9 implementation and resource review

The existing CLI retains its positional arguments and adds timing fields to stderr. `NEURX_GPU_TRACE=1` emits per-position prefill, sample and decode events including token IDs. Timing definitions and commands are in `cmd/glm47_gpu/README.md`. A real-model test first failed against the baseline with `missing timing tokenize_ms`, then passed against the rebuilt CLI. This is instrumentation, not a speed optimization; no CUDA kernels, 47-layer forward path, tokenizer, GGUF semantics or ledger implementation were modified.

Independent tests in `tests/glm47_gpu_phase09` compare the native CPU and GPU generation results, exercise CLI error handling and timing, and check allocation capacity and repeated requests. Details and scope are in `PHASE09_TEST_RESULTS.md`.

## Ownership and execution review

- The GGUF reader opens a regular file, maps it read-only, checks metadata and tensors, and unmaps/closes on normal destruction and constructor failure. The tokenizer validates model/pre-tokenizer metadata, vocabulary and merges. The decoder validates the 47-layer model through `GlmCpuModel`.
- Generation validates prompt plus maximum generated tokens against 2048 and checks `47*576*sizeof(float)` bytes per position against its KV budget before creating GPU buffers. The 47 MLA workspaces also contain scratch, scores and probabilities; `kv_bytes` is payload accounting, not total GPU allocation.
- Generation owns embedding, input, hidden, mask, logits and selected-token device buffers. The decoder owns two activations, MoE scratch, 47 attention workspaces, and an expert cache. The output head owns its weights, norm and scratch. Each `Buffer` registers a device allocation in the ledger and uses resource transactions; completion waits for recorded CUDA events before release. The expert cache owns pinned host staging and ledger-registered device slots. The current decoder uses device 0 and the default borrowed stream.
- Each layer currently copies attention and shared/dense weights from the mapped checkpoint to host packing buffers, allocates temporary GPU buffers, uploads them and synchronizes resource transactions. Four selected experts per MoE layer are staged through the bounded cache, and routing IDs are read back to the CPU. These are plausible overhead sources; no attribution or speedup is claimed without profiling and controlled before/after runs.
- Position is checked before `forward_next` and advances only on successful execution; reset sets position to zero. A failed forward marks the decoder unusable. Quarantine on uncertain CUDA completion intentionally prioritizes avoiding unsafe release; actual allocation/event/synchronization failures and long-lived cleanup remain incompletely tested.

This is experimental synchronous single-sequence inference, not production serving. Validation results do not establish general memory safety or correctness for arbitrary models and contexts.
