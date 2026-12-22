# Phase 5.13 allocation lifecycle audit

Date: 2026-12-21 (Asia/Shanghai). Status: SOURCE AUDIT RECORDED; implementation and production acceptance BLOCKED/PENDING. No Phase 5.13 product code has been changed and no GPU test has been run.

## Baseline and evidence

Evidence directory: `phase513_audit_20261221/`. `manifest.json` records timestamps, exact commands, exit codes and selected source/binary SHA256. Raw working tree status, tracked binary diff, Git worktree state, GPU/process snapshots, compiler/sanitizer versions and expanded production build are separate files. `cuda-sites.txt` indexes 160 matching allocation, copy, kernel, library, stream/event and lifetime lines in the selected source set. This is a source inventory, not enumeration of runtime instances or opaque library allocations.

- HEAD: `9aaa4a3ca4f02744c2bfee441101b5a564b7b1c2`, branch recorded in `branch.txt`. This supersedes the older HEAD in Phase 5.12 reports.
- Installed `artifact/build/serving_native/neurx_serve`: SHA256 `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385`. Existing executable was neither rebuilt nor overwritten. Its correspondence to current HEAD/full sources is not proven.
- Pre-existing tracked attention change, retention header, Phase 5.12 reports, tests and evidence remain present. `status.txt`/`diff.txt` capture them before this phase's documents.
- RTX 4060 Ti, 16 GiB; driver 580.196.07; nvcc 12.0.140; driver advertises CUDA 13.0 compatibility. Initial interactive snapshot: 1614 MiB used, GPU utilization 20%; later persisted snapshot is authoritative for its own timestamp. Desktop/graphics workloads are active. No competing compute runner was visible in the initial snapshot; availability must be checked afresh before each GPU test.
- Compute Sanitizer version command was captured, not an instrumented run. Phase 5.12's injection startup failure remains historical evidence, not a new test result.
- No applicable repository AGENTS.md found under `/app/shuwen/neurx` or in its checked parent locations.

## Build and execution boundary

`makefile` lines 1575–1588 and 2860 onward link the native model, `hybrid_moe_bf16.cu`, `hybrid_moe_layer.cu` and all eight Vision source units into the real gateway. `production-build-dry-run.txt` contains the exact expanded command. Production defines `NEURX_PRODUCTION_LEDGER_ENFORCEMENT`, but can still define `NEURX_TEST_FAILURE_INJECTION`; reject that combination before acceptance. Default builds already exclude caller-reported legacy completion unless `NEURX_TEST_LEGACY_LEDGER_APIS` is explicitly enabled. Historical reports describing defaults are not a substitute for this source check.

Real model binding is `qwen35_real_layer.cu::bind_qwen35_layer` -> `MoESession` -> `MoEDecoderLayer` -> `CompleteDecoderLayer`; `Qwen35ModelSession::initialize` later enables expert caches. Model paths use persistent `max_tokens=chunk` workspaces, BF16 intermediate rounding and immutable expert loaders. A toy launcher alone would not exercise this lifecycle.

## MoE allocations and consumers

All rows below currently lack allocation-ledger registration. `Impl::alloc<T>` uses `cudaMalloc`, a local allocation vector and budget accounting. Default stream is used; no explicit stream/event creation, cudaMallocAsync, cudaFreeAsync or cudaMemcpyAsync occurs in these MoE units. Host/device synchronous copies and device-wide synchronizations are not per-consumer authority.

| Allocation (hybrid_moe_bf16.cu) | Owner and storage | Producers, consumers, reuse | Current release / exception exposure |
| --- | --- | --- | --- |
| `router` | MoESession::Impl, BF16 experts*hidden | Constructor H2D upload; `linear_router` every forward | Impl destructor unconditional cudaFree; constructor unwind bypasses outer session retention |
| `shared_gate_w` | Impl, hidden BF16 | H2D; `shared_gate_scalar` | Same constructor/destructor exposure |
| `shared_gate_proj`, `shared_up_proj` | Impl, shared_intermediate*hidden BF16 each | H2D; `shared_gate_up` | Same |
| `shared_down_proj` | Impl, hidden*shared_intermediate BF16 | H2D; `shared_down` | Same |
| `expert_gate_up_bf16`, `expert_down_bf16` | Impl, 2*intermediate*hidden and hidden*intermediate BF16 | Expert-loader H2D upload, then expert kernels; storage overwritten across routes/groups | Must prove previous reader complete before overwrite; current default-stream/copy ordering has no ledger evidence |
| `cached_gate_up`, `cached_down` | Aliases of ONE allocation, `3*entries*intermediate*hidden` BF16 | `cache_expert`: hit read or LRU eviction -> upload; expert gate/up and down kernels read subspans | Register base once; do not separately free down alias or slots. Slot id invalidated before upload; metadata is not completion evidence |
| `tmp_gate`, `tmp_up` | Impl, max(intermediate,shared_intermediate) float each | Shared/expert gate kernels write, down kernels and optional trace copies read; overwritten for next token/expert | Needs W/R hazards and independent readers tracked |
| `tmp_scale` | Impl, one float | Shared scalar kernel writes; scale_vec and optional trace read | Same |
| `x_bf16` | Persistent when max_tokens>0; otherwise forward temporary | Host BF16 input upload; router/shared/expert kernels read token subspans | Dynamic field points at freed storage after successful cleanup until next forward overwrites it; do not reuse stale handles |
| `router_logits` | Persistent or dynamic, tokens*experts float | linear_router writes; optional rounding, routing D2H and trace D2H read; final BF16 rounding rewrites | CPU routing is an extra consumer boundary |
| `top_indices` | Persistent or local dynamic pointer, tokens*top_k int32 | CPU top-k H2D; optional trace D2H | Current kernels use HOST routes, not this device index array; still track actual copies |
| `top_weights` | Persistent or local dynamic, tokens*top_k float | CPU weights H2D; final rounding; trace D2H | Same host-route distinction |
| `first_down` | Persistent or optional dynamic, hidden float | Trace-only clear + first expert accumulation; D2H | Trace=false must not invent a consumer |
| `routed_output`, `shared_output`, `final_output` | Persistent or dynamic, tokens*hidden float each | Clear; expert accumulation/shared kernels; add/round kernels; trace and final-output D2H | Track final output reader independently from producer |
| Wrapper `weight` | MoEDecoderLayer::Impl, hidden float | Constructor H2D; RMSNorm reads each forward | Constructor catch and destructor cudaFree without tracked completion |
| Wrapper `x`, `normed`, `out` | Wrapper Impl, max_rows*hidden float each | x H2D -> RMSNorm -> normed D2H -> host MoE -> out H2D -> residual add reads x/out -> out D2H | Wrapper has no quarantine state; constructor catch/destructor free unconditionally on error |

`alloc` vector insertion failure currently frees the just-allocated pointer before any use, but failure during later bookkeeping and partial construction must be tested. Forward's `dalloc` adds a second temporary vector record after allocation registration in the local owner; failure can leave an allocated object not in the cleanup list. `cleanup` calls cudaFree before checking/removing the ownership-vector entry. A cudaFree error leaves uncertain release status. Outer `forward` catches all exceptions, marks MoE QUARANTINED and retains all remaining allocation storage through process teardown. This protects neither constructor unwind nor the wrapper. `try_enable_decode_cache` is mutex-serialized but likewise lacks ledger enrollment.

Other consumers: `launch_router_bf16` is also used by the language-model logits head on activation/head/logits allocations. That exported raw launcher is a separate model path, not automatically migrated by replacing the MoE router call. `cast_bf16`/`clear_bf16` in the MoE TU have no observed forward caller. Their existence is not evidence of a live allocation consumer.

## Vision allocations and handoff

Vision currently keeps checkpoint weights/embeddings in host containers and allocates fresh GPU buffers per operator. There are NO explicit persistent user-owned Vision device allocations in the inspected encoder/block/operator chain. Runtime/cuBLAS opaque allocations still exist; persistent model-session allocations downstream are separate. Every GPU allocation below currently lacks ledger registration; stream 0 is used, with synchronous cudaMemcpy and no explicit stream/event ownership.

| Unit | Allocations and actual consumers | Release / partial failure |
| --- | --- | --- |
| qwen35_vision_patch.cu | `dp`: input H2D, BF16-round and GEMM input; `dw`: weight H2D, BF16-round and GEMM input; `db`: bias H2D and bias-kernel input; `dout`: GEMM output, bias kernel, D2H. Observer may read each at named stages | Four stack `Buffer`s unconditionally cudaFree. `Blas` owns handle; math-mode setup catch and destructor destroy it. cuBLAS stream defaults implicit; make stream binding explicit and retain handle on uncertain work |
| qwen35_vision_norm.cu | `in`, `w`, `b`: H2D, layer_norm reads; `out`: kernel writes, output D2H; observers can independently read all four | Stack Buffer destructor unconditional cudaFree, including observer or copy exceptions |
| qwen35_vision_attention.cu | qkv produced by patch projection and read back to host; `dq`: qkv H2D, rotate in-place, attention reads, optional rope observer; `ds`: attention scratch writes/reads; `out`: attention writes, observer and D2H read; host attended data then projection | Three unconditional Buffer destructors; partial construction frees earlier buffers; projection creates its own separate allocations |
| qwen35_vision_mlp.cu | fc1 projection returns host vector; `dev`: H2D, GELU in-place, D2H; fc2 projection uploads result again | Explicit cudaFree on normal and catch paths; failure of normal free can enter catch and retry free |
| qwen35_vision_merger.cu | norm -> fc1 host intermediates; `dev`: H2D, exact GELU, D2H; fc2 produces final embeddings on host | Same normal/catch free retry exposure |
| qwen35_vision_encoder.cu / block.cu / position.cpp | Encoder orchestrates patch -> positions -> blocks -> merger; block residuals and positions are host operations; checkpoint tensors read into host vectors | No direct CUDA allocations in these orchestrators; host vector lifetime matters at upload/readback boundaries |
| qwen35_vision_observer.h | `observe_vision_device` optionally performs D2H into local host vector; `select`/`capture` callbacks may throw | Must track observer D2H lease, retain staging until completion, and quarantine on uncertain CUDA copy; cannot infer no observer from default-off behavior |

Actual handoff: `openai_gateway.cpp::build_prompt_and_images` calls encoder.encode, moves HOST visual vector into Qwen35ImageSpan, then calls `Qwen35ModelSession::prefill_images`. Model run copies selected host spans into per-chunk host embeddings. Decoder wrappers subsequently upload them. No Vision device-pointer ownership transfer currently exists. Preserve host-mediated API; record producer readback completion, host ownership, and each downstream upload/compute completion separately. The `qwen35_vision_chat.cpp` CLI is an alternate entry point to the same operators and also must compile against guarded interfaces.

## Current authority and gaps

`resource_ledger.h`: allocation Id is monotonically increasing and functions as a process-local generation; stores base address/owner/device/bytes. Multiple consumer LeaseIds have private attach/finish methods. Transfer allowed only REGISTERED/COMPLETED; release only COMPLETED; missing/duplicate/wrong-owner release denied. Raw public release callback and transfer remain trust boundaries. REGISTERED-but-never-used allocation cannot currently be reclaimed through release. Owner token is caller supplied, not a unique lifetime identity by construction. Completed lease histories grow indefinitely.

`cuda_resource_use.cuh`: each use acquires one allocation lease and owns event creation/record/sync/destroy. Caught submission/completion error or scope abandonment quarantines that allocation. Failed events can remain retained. No event-query path exists. No multi-buffer transaction exists. Submission callback runs under the process-wide ledger mutex; nested lease submission deadlocks. `CudaScopedAccess::launch` gives a callback pointer and stream; noncopyability does NOT prevent saving that pointer, capturing another untracked pointer or using a different stream. A migration that merely wraps current raw-pointer lambdas does not meet this mission.

Gateway cancellation is cooperative, checked around model calls, not passed into each MoE/Vision GPU operation. `finish_cancel` resets under model_mutex; session health and request references do not reconcile allocation leases. Shutdown stops scheduler and joins workers; Runtime retains a non-READY model. Model initialization can unwind locally held layers before the outer Runtime retention applies. `CompleteDecoderLayer::reset` resets only the mixer, calling MoE stateless; new quarantined MoE owners must never become usable through that assumption.

## Next gate

Design: `docs/superpowers/specs/2026-12-21-phase513-cuda-lifecycle-design.md` (repository-relative).

First bounded path: real cached single-token BF16 MoESession forward plus decoder wrapper, with small deterministic fixtures exercising the same production operators. Then broaden MoE tests to grouped prefill, uncached/dynamic and trace branches before real-model acceptance. No Vision implementation until selected MoE tests pass. No production PASS from a source audit or historical test result.

## Fresh host baseline verification

`baseline-checks.json` records exact commands and exit codes. Default/production legacy API compile-negative checks passed; the host acquisition-versus-release test passed 1,000 races. These are existing authority/interface baseline checks, not MoE/Vision acceptance. All files in the original selected-source/binary SHA256 manifest still matched after these checks. No GPU numerical baseline or CUDA lifecycle test was run.

Design builder review (independent agent, supplied design contents): no important unanswered questions. This is a planning review, not code/security verification. Design approval is still pending before an implementation plan or product edits.
