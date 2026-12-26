# Phase 0.8 implementation plan

1. `src/runtime/model/glm47/output_head_gpu.{h,cu}`: synchronous ledger-managed Q6_K output head, GPU RMSNorm, logits and masked greedy argmax; validate real checkpoint logits and CPU sampling.
2. Generalize `decoder_gpu.{h,cu}` and MLA workspaces for per-layer persistent latent/rotary state and explicit position/sequence capacity, preserving the existing position-zero interface.
3. Test real short-prefill and cached decode against independently evaluated CPU states and logits; then integrate tokenizer/embedding, stopping and 32-token generation only after the preceding checks pass.
4. Exercise failure, cancellation and lifecycle behavior within the stated synchronous boundary; run prior regressions and Compute Sanitizer. Record results and remaining blockers without claiming unmeasured performance or production readiness.
