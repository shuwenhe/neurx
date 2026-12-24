# NeurX serving and benchmark roadmap

Status: **DESIGN ONLY — no comparative benchmark has been run.** Runtime safety gate in `../phase5_runtime_safety/PHASE514412_DESIGN.md` precedes implementation of these optimizations. Existing file names are candidate reuse points, not proof of production integration.

## Current path

`src/serving/native/request_scheduler.h` admits one active request, with a bounded FIFO queue; `openai_gateway.cpp` holds `model_mutex` around the shared Qwen session. This is serial serving, not token-level continuous batching. `src/inference/scheduler/continuous_batch.s` currently represents counters/state transitions. `src/inference/cache/block_manager.s` models blocks, reference counts and generations; prove integration with actual CUDA KV lifetimes before reuse. `src/inference/optimization/cuda_graph_engine.s` models graph nodes/operations, not evidence of actual CUDA graph capture. `backend/platform/cuda/hybrid_moe_bf16.cu` implements a per-session expert cache; its host control and synchronization constrain batching. `benchmark/result.schema.json` includes three engine names and basic metrics but lacks run artifacts and sufficient workload/environment provenance.

## Proposed runtime

- **Continuous batching:** single scheduling owner manages request states WAITING, PREFILL, DECODE, FINISHING and terminal; admit/remove each iteration with isolated per-request KV and output state. Enforce bounded queues, fairness, cancellation and lifetime obligations from the safety design. Avoid claiming parallel execution from mere concurrent request admission.
- **Token budget:** per-step cap covers decode tokens and prefill chunks; reserve decode slots for latency, use age/deadline-aware deficit accounting for prefill and bound starvation. Reserve actual GPU workspace/KV before dispatch; overflow yields backpressure, never partial unsafe mutation.
- **Chunked prefill:** cap chunk by remaining token and memory budgets, advance offsets only after completed GPU work, and compare chunked versus unchunked logits. Test long-prompt fairness and cancellation at every chunk boundary.
- **KV blocks:** generation-tagged physical block handles and request tables; reserve atomically, track in-flight GPU consumers, copy-on-write shared tails and defer physical reuse until completion. Test OOM rollback, ABA, concurrent cancellation and reuse.
- **Prefix cache:** key on exact model revision, tokenizer/template, positional configuration, adapters and tokens; tenant isolation unless explicitly shared. Refcount immutable completed blocks; never publish partial or in-flight data. Measure cold and warm separately.
- **MoE dispatch:** group routes by expert and batch compatible tokens while preserving token/expert weight order and deterministic policy. Cache immutable expert weights with pinned in-flight leases; prove eviction and upload safety before throughput tuning.
- **CUDA graphs:** capture only stable shapes, buffers and control paths with generation-checked ownership; graph launches create the same completion obligations as normal kernels. Use bounded shape buckets and eager fallback for variable paths; validate numerical parity and graph invalidation.

## Reproducible benchmark framework specification

Build a version-pinned harness with three independently launched OpenAI-compatible endpoints and one common streaming client. Record git revisions, image digests, build flags, model and tokenizer checksums, precision/quantization, generation parameters, context, GPU topology/VRAM, driver/CUDA, clock/power and contention, OS, server commands, cache state and full workload seed. Run engines one at a time on identical hardware with the same effective model/configuration; mark unsupported configurations as SKIP rather than substituting a different model or precision. Verify response semantics and token counts before timing.

Use fixed prompt corpus and explicit input/output length distributions; include short/long, cold/warm prefix, single/concurrent and open-loop arrival-rate sweeps, plus overload and cancellation. Store request timestamps, streamed chunks, actual tokens, error/status, raw logs and resource telemetry. Define TTFT from client send to first nonempty output; E2E from send to completion; report inter-chunk gaps separately from per-token latency because chunks may contain multiple tokens. Compute TPOT per request as (E2E−TTFT)/(output tokens−1) only when output tokens >1. Report throughput, p50/p95/p99, failure rate and SLO-qualified goodput with an explicit denominator; include timeouts and errors rather than silently excluding them. Use warmup, at least three independent repetitions, confidence intervals or raw distributions, and report settings/cache state for each run. Never infer results from README claims.

`benchmark/result.schema.json` is a starting point; version an expanded schema rather than silently changing 1.0. Implement endpoint adapters, workload replay, robust SSE parsing, raw JSONL capture, metadata collection, output validation and a summary calculator; add fixture tests for empty/partial SSE, cancellation, multiple tokens per chunk, errors and zero/one output token. Validate runner against a deterministic mock, then run all three real servers and publish raw artifacts. The framework is **not yet implemented** and no speedup is claimed.

Reference definitions: [vLLM benchmark CLI](https://docs.vllm.ai/en/stable/benchmarking/cli/) and [vLLM online benchmarking API](https://docs.vllm.ai/en/stable/api/vllm/benchmarks/serve/). Pin actual engine versions and confirm supported flags at execution time.

## Ordering and gates

1. Safety contract, tests and acceptance first; maintain serial serving until resource ownership is proven.
2. Build the benchmark harness and baseline a supported common model with correctness and stable error-free runs. Publish workload and raw results.
3. Introduce KV ownership, then chunked prefill and token scheduler behind feature gates; compare against the serial baseline for numerical and cancellation equivalence.
4. Add prefix reuse, grouped MoE, then graph capture; measure each independently under identical workloads and rollback on regression. Never trade safety/correctness for a headline throughput figure.
