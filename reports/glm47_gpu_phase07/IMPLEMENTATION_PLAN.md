# GPU decoder implementation plan

Goal: validate one synchronous, checkpoint-backed decoder layer interface, starting with layers 0–3 and progressing only after each milestone passes.

- `layer_cuda_component.{h,cu}`: add the dense layer-0 Q4_K/Q6_K gated FFN launcher, with caller-owned device buffers, explicit extents and ledger-protected submission. Test against `layer_mla_step` on real weights.
- `tests/glm47_gpu_phase07/decoder_gpu_test.cu`: generalize the phase 0.5 checkpoint harness to select dense layer 0 and MoE layers 1–46, use persistent ping-pong activations and GPU checkpoints for delayed independent CPU validation. Preserve GPU routing and `ExpertCudaCache::with_expert_group`; no host activation handoff.
- Validate 4 layers, then 8, 16, and 47 in order. For each record per-layer errors, routing, timing and memory; reject unsupported tensor metadata. Use one-position synchronous execution only and never present this as production inference.
- Re-run `tests/glm47_gpu_phase02/run_tests.sh`, phase 0.4, phase 0.5, applicable ledger tests, and memcheck. Record binary hashes, exact commands, statuses, hardware and limitations in phase 0.7 reports.
- Keep all weight staging and operations within existing ledger completion/quarantine semantics. Production asynchronous serving remains excluded.
