# Phase 5.14.4.7 — submission coverage and quarantine drain

**Status: PARTIAL / BLOCKED. Do not treat the gateway as production accepted.** This phase provides a repeatable lexical inventory and new validation evidence; it does not complete authorization coverage or implement verified quarantine drain. No production runtime behavior was changed in this phase. Quarantined resources remain unavailable for ledger-mediated reuse and are retained when completion is uncertain. This is isolation, not verified reclamation.

## Baseline and provenance

HEAD `c0164822443ab0f6b3e6a8373ff11aeb6c73ec57`, with the Phase 5.14.4.6 work uncommitted. The complete status, tracked binary diff and source hashes at phase start are in `phase51447_evidence/baseline-status.txt`, `baseline.diff` and `baseline-source-hashes.txt`; untracked source contents are not included in `git diff`. The preceding report and its source snapshots remain available. Installed gateway SHA-256 `b2d4ce05385aba7779c38516657456b36fa77f687ffbb6b5f3602844eb499385` at baseline.

`phase51447_evidence/build.sh` is the exact expanded production build command with a separate output directory. The fresh isolated binary is `/tmp/neurx-phase51447-gateway/neurx_serve`, SHA-256 `0882e6c321d7fa7960ee603eb07862d89b7a83f3a9d034c65a25d2b84931b823`; see `build.log`, `build.exit`, and `binary.sha256`. The gateway command links attention, decoder, DeltaNet, MoE, and vision translation units. Baseline GPU is RTX 4060 Ti; see `gpu-before.txt`. Existing GPU process/free-memory admission checks are used by the real-model probes.

## Submission inventory and disposition

Run `python3 tests/inference_server/phase51447_submission_inventory.py` to generate `phase51447_evidence/submission-inventory.csv`; `--check` fails if its contents no longer match the sources. The inventory records path, line, kind, build scope, source-line text and SHA-256. It found 396 lexical candidate lines: 124 in translation units in the recorded gateway command, 2 in headers of unresolved inclusion scope, and 270 in other source translation units. Categories are 212 kernel-launch lines, 5 asynchronous-memory lines, 100 synchronous-memory lines, 77 cuBLAS-call lines and 2 stream-ordered-allocation lines. Counts are lines rather than individual operations. Every candidate is marked **UNRESOLVED**, intentionally: this is a reproducible screening inventory, not a complete semantic call graph or proof of authorization. Patterns may match comments or non-submitting library configuration and may miss macros, function pointers, multiline constructions, generated code, other libraries, or external submissions. Reachability and ownership must be reviewed per site.

| Area | Current disposition |
|---|---|
| Attention forward, `hybrid_attention_cuda.cu:189-203`, `:225-261` | A request-scoped hook calls lifecycle authorization after grouped reservations. The three async position uploads, attention kernels and KV-cache copies shown there use the `run` transaction helper. This coverage depends on the thread-local scope and is not globally enforced. |
| Attention initialization, `hybrid_attention_cuda.cu:92-99` | Legacy single-lease allocation initialization and upload; ownership is registered but it is not shown to have request authorization. Initialization-only status is not sufficient proof when reachability is not established. |
| Attention call without scope, `attention_cancellation.h` | An entirely absent hook permits submission; a check-only scope fails closed. A cross-thread call loses thread-local context unless explicitly propagated. Legacy bypass remains. |
| Model session and decoder, `qwen35_model_session.cu:262-265`, `hybrid_decoder_layer.cu:137,153` | Direct kernel launches outside the attention transaction helper; request authorization and resource ownership not established by this audit. |
| DeltaNet, MoE, vision, other linked sources | Present in recorded gateway link command; source-site screening exists, but no comprehensive authorization or ownership proof. MoE and vision were not migrated, in accordance with phase scope. |
| Unlinked or test code | Not present as a translation unit in the recorded command does not establish non-reachability through includes, dynamic loading, other binaries, or build configurations. Not automatically classified test-only. |

Thus complete production submission audit, no unauthorized submission, and legacy bypass elimination remain BLOCKED. `submit_lease`, legacy `submit_group`, and `release` still hold the global ledger lock around callbacks or CUDA operations. The lexical tool does not enforce runtime authorization.

## Cancellation and ownership

The previous phase's request lifecycle mutex makes `cancel()` and `try_authorize_submission()` mutually ordered for the scoped attention path. A transaction reserves operands before authorization; cancellation first denies that submission; authorization first permits the already-reserved transaction to proceed and requires completion or quarantine independently of request lifetime. A transaction object is assumed single-thread owned. This protocol does not cover every production submission and does not order against a physical disconnect until polling observes it. No cancellation checkpoint proves CUDA completion.

## Quarantine, event ownership and drain

`CudaAllocationLedger::release` only accepts COMPLETED entries; QUARANTINED entries cannot be released through that API, and attention reset rejects a quarantined session. Reservations have consumer lease IDs, but events created during a transaction are attached to ledger leases only on publication. Constructor, record, or publication failure can leave already-enqueued waits and unpublished event handles without complete retained metadata. Therefore no algorithm was added that changes quarantine into reclaimable on a host flag or a partial synchronization. A verified drain must prevent new submission, account for claimed callbacks and all consumer streams and event references, establish real completion, reconcile all leases and serialize against destruction. That proof and implementation remain BLOCKED; process-lifetime retention is the present fallback.

## Tests and failure matrix

Host cancellation ordering and 1,200 races each passed uninstrumented, ASan, and ASLR-disabled TSan; see `host.log`, `asan.log`, `tsan.log` and their exit files. These are host tests of the existing scoped protocol, not complete production or GPU stress coverage. The existing Phase 5.14.4.6 component binaries were rerun against the current unchanged runtime sources; they are not the new gateway binary. See the final validation addendum for their results.

Event creation, event record, publication, stream-wait insertion, partial waits, kernel submission, cancellation during preparation/commit, quarantine during completion, and drain versus destruction were not exhaustively injected in this phase. Discoverability of every pending event reference and safe recovery after simulated failure remain BLOCKED. No actual CUDA hardware failure was induced or claimed.

## Recovery, disconnect, inference and sanitizers

See the final validation addendum below for this phase's results. Ordinary cancellation, post-quarantine recovery, multiple sessions and fresh-process recovery must be assessed separately; a new normal process does not prove recovery after a quarantined process. Disconnect observation does not release GPU ownership. Compute Sanitizer previously failed before its first instrumented API call and remains BLOCKED unless a new successful instrumented run is recorded.

## Acceptance

| Criterion | Status |
|---|---|
| Complete production submission audit; no unauthorized submission; atomic coverage; legacy bypass elimination | BLOCKED |
| Event lifetime and partial transaction failure safety | BLOCKED |
| Verified drain and safe reclamation | BLOCKED |
| Same-process isolation and recovery; fresh-process recovery after quarantine | BLOCKED |
| Disconnect handling across all requested phases | BLOCKED |
| Multi-stream lifecycle and complete regression | BLOCKED |
| Real Qwen3.6 inference and exact-binary provenance | See final validation addendum; scoped tests cannot establish full model correctness. |

The immediate work is semantic classification of all reachable submissions, a request context carried to every authorized operation, complete ownership of unpublished events and callbacks, then a drain protocol with deterministic CUDA failure and concurrency tests. Do not deploy this binary on the basis of this report.

## Final validation addendum

The exact commands for the serial real-model runs are preserved in `phase51447_evidence/inference.sh`; full output, server logs, exit codes and GPU admission observations are alongside it. All five probes exited 0 against the fresh binary:

- Text HTTP 200 with four completion tokens; multi-token SSE HTTP 200 with three content tokens and `[DONE]`. The SSE server logged queue start `22159163 ms` and first token ready `22170335 ms`, giving 11.172 s server-side time to first token. The two tokens after the first over the 1.868 s until request completion give approximately 1.07 tokens/s including final request overhead; this is a short smoke-test estimate, not a throughput benchmark. The client observed its first SSE event at 11.173 s and completion at 13.040 s.
- Image HTTP 200 and one output token; this is not a vision accuracy evaluation. Image probe GPU memory was 1,376 MiB used / 14,573 MiB free before and 1,339 MiB used / 14,609 MiB free afterward. These are snapshots, not peak process or peak GPU memory.
- Decode cancellation delivered the cancellation event and a same-process recovery request returned HTTP 200. A separate real-model test returned cancellation 202, cancelled request 409, queued request 200 and subsequent request 200.
- An abortive TCP disconnect after first SSE content was observed as cancellation and followed by a same-process HTTP 200. Disconnect at preparation, after authorization, during a held GPU operation or while a different request is queued was not forced.

`phase51447_evidence/run-extra.sh` records admission checks and reruns pre-existing component binaries built in Phase 5.14.4.6 from the same unchanged runtime sources. The real CUDA authorization test passed cancellation-first and authorization-first, including a gated kernel. Production attention test callback counts, independent ledger access during a callback, and concurrent quarantine blocking publication passed. Existing failure-injection tests passed stale reservation/partial-wait and simulated post-submission event-record interruption; the independent-producer multi-stream dependency test passed. These do not establish full event-reference or drain correctness.

The numerical attention component output matched `phase5142_evidence/numerics-after.txt` byte for byte, so maximum observed absolute and relative differences for that recorded output are zero; `numerics.txt`, `numerics.exit`, and `numerics-compare.exit` contain the evidence. Normal multi-token decode exercises KV-cache use, but comprehensive reuse and generation safety remain unproved.

Compute Sanitizer was rerun with ASLR disabled, the explicit injection path and memcheck; it exited 255 before the first instrumented API call (`compute-sanitizer.log`). It is BLOCKED, not PASS. Host ASan and TSan passed the scoped 1,200-race test. `git diff --check` and the inventory `--check` passed. The tested gateway is preserved as `phase51447_evidence/neurx_serve` with the same hash recorded above; `final-hashes.txt` also confirms the installed gateway remains unchanged.
