# NeurX Phase 5.13 CUDA resource lifecycle design

Date: 2026-12-21. Status: PROPOSED, awaiting design approval. Product implementation not started. Production acceptance remains BLOCKED. User mission ends at “Cancellation during GPU”; assume cancellation while work is pending without inventing any missing later phases.

## Intent and constraints

Extend the existing authoritative CudaAllocationLedger and runtime-owned event mechanism to actual MoE and Vision GPU accesses. Prevent free, overwrite/reuse or owner transfer without completion evidence for all affected consumers. Preserve numerical operations/order/BF16 rounding, model APIs and host-mediated image handoff. Keep existing attention/Phase 5.12 changes. Do not claim whole-model safety: persistent attention/KV/model-head and opaque CUDA/cuBLAS internals remain independently audited exclusions until actually migrated.

Source findings and allocation rows are in `reports/phase5_runtime_safety/PHASE5_13_ALLOCATION_LIFECYCLE_AUDIT.md`. Baseline evidence: `reports/phase5_runtime_safety/phase513_audit_20261221/`. Existing installed gateway must remain untouched; builds and test evidence use unique paths. Do not commit unrelated work. Implementation may stay in the requested checkout because required attention/retention work is uncommitted; any isolated checkout must include that exact baseline without resetting or hiding it.

## Approaches

1. Adopt existing submit_scoped callbacks unchanged: small change but callbacks can escape raw pointers and omit kernel operands. Does not meet the specified contract.
2. Extend existing ledger with opaque typed buffer views and closed, named CUDA operations. Runtime owns addresses, validates all operand views and schedules leases/events. Selected recommendation; reuses authority while closing the new paths' callback escape.
3. Replace CUDA execution engine / allocator wholesale: broad rewrite across unrelated paths, much greater numerical/regression risk. Deferred.

Implementation choices below are the agent's proposal. They are not claimed as user-approved.

## Allocation ownership

Add a noncopyable managed allocation in `backend/platform/cuda/cuda_managed_allocation.cuh`, backed by the existing process-lifetime ledger. A monotonic owner identity is minted per owner domain, rather than using a recyclable Impl address as lifetime identity. Allocation Id is the generation; reject wraparound, duplicate live address, stale generation and wrong device/owner.

Views hold Id, owner, device, offset, length and element type; they expose no raw-pointer accessor, implicit conversion or generic pointer callback. Cache slots and top-k/workspace aliases are bounded views into registered bases. Register cache storage once. Only trusted named execution implementations may resolve addresses. Audit each such implementation for every operand, range and stream; this is a bounded source enforcement claim, not proof against arbitrary malicious C++ elsewhere.

Registration occurs immediately after successful cudaMalloc and before publishing a view or submitting work. Owner bookkeeping must be strongly exception safe: reserve records before allocation where possible; on registration/bookkeeping failure, free only an allocation proven never submitted and record that action. If that release fails, keep a nonallocating retained record and fail closed. Never attempt a second free after an uncertain first free. Never release unknown registration or ownership from a destructor.

Extend authority to release REGISTERED allocations proven never submitted, under the same mutex as acquisition; preserve normal release checks. No caller completion API is added. Successful free records RELEASED; free failure records QUARANTINED and pointer status is treated as unknown. Owner shutdown first rejects new operations, then reconciles all allocations; retain unresolved allocations AND staging/events/library handles through process teardown.

## Submission and completion

Extend existing internal lease machinery for multi-resource operations. Resolve/validate all typed operand views, access modes (read/write), generations, owner and device, and acquire one consumer lease per allocation/operation/stream before submission. Deduplicate overlapping aliases of the same base. Acquiring several resources and submitting must serialize with owner close/quarantine/release as one authority decision; do not nest public submit callbacks under the same ledger mutex. Roll back only reservations with no submitted work; uncertain partial submission quarantines every participating operand and the owner.

Read/read consumers may coexist across streams. Write/overwrite/reuse requires the prior read/write consumers complete or an explicit runtime-owned event wait dependency proving the ordering. Track dependencies by operation and actual stream; same-stream order alone must not silently mark a previous lease complete. Start with explicit completion waits between mutation phases for correctness. Multi-stream support is verified with gated consumers; production single/default-stream behavior is preserved until separately validated.

An operation records runtime-owned event(s) after final GPU submission, attaches each event to its private lease records and seals submission. Query returns pending for cudaErrorNotReady; other query errors quarantine. Synchronization and event destruction failures also fail closed. Only successful runtime CUDA completion verification can finish leases. Do not hold ledger mutex across blocking CUDA waits. Completion-versus-quarantine is rechecked atomically: a late successful event cannot undo quarantine. Cancellation closes admission and preserves pending dependencies; it never reports GPU completion.

Preserve mRoPE API behavior and regressions. The new managed operations cannot use existing public launch callbacks or pass untracked pointers as captured operands. Closed operators in the MoE/Vision CUDA translation units are the only address-resolution boundary. Do not expose a public generic kernel/host-function API as a substitute.

## Host and external resource lifetime

Managed upload owns copied staging, preferably pinned for async transfer, before submission. The operation retains staging until its event completes; on uncertainty retain staging with the owner. ExpertWeights temporaries and converted BF16 vectors must not unwind while DMA may access them. Managed readback similarly owns destination staging until completion, then copies/moves to caller host vectors. No callback captures stack storage that may disappear.

Wrap cuBLAS handle in the operation owner, explicitly bind its stream, and enroll every GEMM operand. Keep scalar pointer mode host and preserve math mode/numerical settings. Do not destroy handles, events or streams while work/completion is uncertain. Library internal allocations are opaque and covered only by handle lifetime/operation ordering, not fictitious ledger entries.

## MoE first

Migrate the existing `hybrid_moe_bf16.cu::MoESession` allocation helper and operations; migrate wrapper allocations/RMSNorm/residual operations in `hybrid_moe_layer.cu` as part of the same accepted path. Named operations cover upload/readback/clear/router/round/shared gate-up/shared down/scalar/scale/expert gate-up/expert down/add and wrapper norm/residual. Preserve host routing/sort, immutable expert behavior and BF16 rounding.

First scoped gate is one-token cached decode (persistent workspace, round_intermediates=true, immutable_experts=true, cache entries>=top_k). Verify both float and raw BF16 expert upload formats, cache hit/miss/eviction, independent gate-up/down readers, output readback and constructor/destructor paths. Reuse and cache eviction wait for old readers; reject owner operations after quarantine. Constructor-unwind cleanup must work without the outer MoESession destructor. Wrapper cannot free or reuse after child failure; reset cannot resurrect a quarantined MoE owner.

Then extend checks to trace=true/false, max_tokens=0 dynamic workspaces, repeated bounded workspaces, grouped prefill and real checkpoint inference through the unchanged source. These remain mandatory for Phase 2; until covered they are explicit unaccepted branches, not accepted production behavior. No changes to Vision code before the scoped gate passes; no final production build acceptance before full MoE branches pass.

## Vision after MoE gate

Reuse managed allocation/views/operations in patch, norm, attention, MLP and merger. Enroll observer D2H as an independent consumer; callbacks receive completed host vectors only. Existing encoder/block/position host orchestration and public vector signatures remain. Vision has no explicit persistent device buffer in this implementation; all operator buffers and library handles must be tracked, and repeated-call tests verify their release. Any persistent buffers introduced by implementation require the same ownership protocol.

Transfer remains host mediated: patch/GELU/attention/GEMM producers -> independently completed Vision readback -> host vector in Qwen35ImageSpan -> separately tracked language decoder upload and consumers. Do not invent a GPU ownership transfer. Existing downstream untracked model components remain exclusions, explicitly documented; add the required host-staging/upload lease boundaries that this handoff actually traverses.

## Failure and acceptance matrix

Tests must be written/run red before code changes and record green evidence per case. Use host authority tests and real CUDA source tests; injected failures are labeled simulated, not hardware faults. GPU host gates must have bounded waits and RAII cleanup to avoid hung tests on failed assertions.

| Condition | Required observation |
| --- | --- |
| Allocation admission / allocator failure | No published invalid handle; earlier used allocations released only with completion evidence; untouched allocations safely reclaimed |
| Partial constructor / registration bookkeeping failure | No outer destructor assumption; submitted resources and staging quarantined/retained; never-used storage reclaimed once |
| Kernel submission failure, including partial multi-operand submit | Every affected operand and owner quarantined; no later reuse/free; fresh process can run normal inference |
| Event create / record / query / sync / destroy failures | No caller-reported completion; no early release or transfer; host staging retained when uncertain; no event/stream destruction assumed safe |
| Two streams/consumers, one blocked | Completing one cannot free/reuse/transfer while other pending; explicit producer->consumer dependency required; reverse completion order supported |
| Cancellation during GPU work | Deterministically request cancellation after submit and before event completion; reject new uses, keep pointer/storage valid; drain or quarantine; gateway next request cannot inherit unsafe state |
| Session destruction / shutdown with pending work | Close admission before teardown; retain unresolved GPU/staging/library objects; no raw free from unwinding; workers joined without claiming false completion |
| Owner/generation violations | Wrong owner/device, stale generation, double release, missing entry and transfer while pending rejected |
| Numerical regressions | Compare exact current BF16 outputs/routing for fixed deterministic fixtures; checkpoint comparison uses unchanged pre-change baseline/tolerances captured before migration, never widened to make lifecycle tests pass |
| Observer / loader / host-container exceptions | No dangling DMA source/destination; pending work retained; no double-free during catch cleanup |

Use current phase511 host/multilease/mRoPE tests and next_mission_legacy_guard as regressions; add production compile-negative checks for failure-injection flags, pointer accessors, private completion methods and untracked managed kernel operands. Existing phase511 tests combine production and failure injection; split test-only injection target from production target rather than silently weakening the new build guard.

Capture pre-change numerical fixtures before implementation. Before GPU runs verify process identity/free memory anew; do not stop unrelated processes. Use unique build outputs and bounded subprocess timeouts. Save full compile/run commands, exit codes, selected/all linked source manifest, binary SHA256 and logs. Real gateway text/image/cancellation checks must use the exact final isolated binary. HTTP success or nvidia-smi before/after snapshots are not allocation-safety evidence. Compute Sanitizer remains BLOCKED until a genuine instrumented run succeeds; document unresolved setup failures honestly.

## Execution and final claims

After design approval, write the implementation plan, run tests first and implement in this session with gate-by-gate evidence. Authoritative owner changes and the MoE gate precede Vision migration. Record coverage for each allocation row and condition; do not mark the mission complete while a required branch/failure test is pending. Scoped PASS may be recorded only for exact executed tests. Production acceptance remains BLOCKED if sanitizer, ownership closure, alternate build enforcement or pending-GPU gateway teardown evidence is missing. No deployment is part of this mission.
