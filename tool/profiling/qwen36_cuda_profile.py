"""Summarize tool/profiling/qwen_cuda_activity.c for one Qwen3.6 native CLI request."""
import argparse
import bisect
import csv
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
import re
from statistics import mean
from typing import NamedTuple


NANOSECONDS = 1_000_000_000
VOCAB_SIZE = 248320
EXPERTS = 256
TOP_K = 8
GATE_UP_BYTES = 4 * 2048 * 512
DOWN_BYTES = 2 * 2048 * 512
COPY_KINDS = {"1": "H2D", "2": "D2H", "8": "D2D"}


class Event(NamedTuple):
    kind: str
    start: int
    end: int
    correlation: int
    value: int
    detail: str


def intervals_ns(intervals):
    total = end = 0
    for start, finish in sorted(intervals):
        total += max(0, finish - max(start, end))
        end = max(end, finish)
    return total


def events_from(path):
    with path.open(newline="") as source:
        for kind, start, end, correlation, value, detail in csv.reader(source):
            event = Event(kind, int(start), int(end), int(correlation), int(value), detail)
            if event.start > 0 and event.end >= event.start:
                yield event


def kernel_group(event):
    name = event.detail
    if "linear_router" in name:
        return "lm_head.projection" if event.value == (VOCAB_SIZE + 255) // 256 else "moe.router"
    if "hybrid_moe_bf16" in name:
        if "expert_gate_up" in name:
            return "moe.expert_gate_up"
        if "expert_down_accum" in name:
            return "moe.expert_down_and_aggregation"
        if any(symbol in name for symbol in ("shared_gate", "shared_down", "scale_vec")):
            return "moe.shared_expert"
        return "moe.buffer_rounding_and_aggregation"
    if "gated_gqa" in name:
        return "attention.qk_softmax_av_and_kv_reads"
    if "kernels6linear" in name:
        return "attention.qkv_and_output_projection"
    if "partial_rope" in name:
        return "attention.rope"
    if "normalize_qg" in name or "normalize_k" in name:
        return "attention.qk_normalization"
    if "hybrid_deltanet_bf16" in name:
        return "deltanet.projections" if "project" in name else "deltanet.state_and_misc"
    if "layer_ops" in name or "kernels12add_in_place" in name or "kernels8rms_norm" in name:
        return "layer.rmsnorm_and_residual"
    if "cast_hidden" in name:
        return "lm_head.activation_cast"
    return "unclassified." + name


def classify(event):
    if event.kind == "kernel":
        return kernel_group(event)
    if event.kind == "copy":
        kind = COPY_KINDS.get(event.detail, event.detail)
        if kind == "H2D" and event.value in (GATE_UP_BYTES, DOWN_BYTES):
            return "H2D.expert_sized"
        if kind == "D2D":
            return "D2D.kv_updates"
        return kind
    if event.kind == "pread":
        return "expert_sized" if event.value in (GATE_UP_BYTES, DOWN_BYTES) else "other_ge_1MiB"
    return event.detail


def router_intervals(events, rows):
    api = {
        e.correlation: e for e in events
        if e.kind == "api" and "cudaMemcpy" in e.detail
    }
    inputs = sorted(
        api[e.correlation].start for e in events
        if e.kind == "copy" and e.detail == "1"
        and e.value == rows * TOP_K * 4 and e.correlation in api
    )
    results = []
    for event in events:
        if event.kind != "copy" or event.detail != "2" or event.value != rows * EXPERTS * 4:
            continue
        match = api.get(event.correlation)
        if match is not None:
            index = bisect.bisect_left(inputs, match.end)
            if index < len(inputs):
                results.append((match.end, inputs[index]))
    return results


def summarize(events, lo, hi, rows, samples):
    groups = defaultdict(list)
    kinds = defaultdict(list)
    for event in events:
        groups[event.kind, classify(event)].append(event)
        kinds[event.kind].append(event)

    def measurements(records):
        elapsed = sum(e.end - e.start for e in records) / NANOSECONDS
        result = {"seconds": elapsed, "count": len(records), "phase_percent": elapsed * 100 / span}
        if records[0].kind in ("pread", "copy"):
            size = sum(e.value for e in records)
            result["bytes"] = size
            result["GB_per_active_second"] = size / NANOSECONDS / elapsed if elapsed else None
        return result

    span = (hi - lo) / NANOSECONDS
    phases = {kind: measurements(records) for kind, records in sorted(kinds.items())}
    breakdown = defaultdict(dict)
    for (kind, name), records in sorted(groups.items()):
        result = measurements(records)
        if kind == "kernel":
            result["kernel_time_percent"] = 100 * result["seconds"] / phases["kernel"]["seconds"]
        breakdown[kind][name] = result

    busy = [(e.start, e.end) for e in events if e.kind in ("kernel", "copy")]
    traces = {
        "phase_span_seconds": span,
        "category_totals": phases,
        "breakdown": breakdown,
        "gpu_active_union_seconds": intervals_ns(busy) / NANOSECONDS,
        "gpu_or_large_pread_union_seconds": intervals_ns(
            busy + [(e.start, e.end) for e in kinds["pread"]]
        ) / NANOSECONDS,
    }
    traces["cuda_memory_api_calls"] = {
        "allocation": sum("Malloc" in e.detail or "MemAlloc" in e.detail
                          for kind in ("api", "driver") for e in kinds[kind]),
        "free": sum("Free" in e.detail
                    for kind in ("api", "driver") for e in kinds[kind]),
    }
    if rows is not None:
        routing = router_intervals(events, rows)
        traces["estimated_cpu_top_k_window"] = {
            "count": len(routing),
            "seconds": sum(end - start for start, end in routing) / NANOSECONDS,
        }
    selected = [sample[1:] for sample in samples if lo <= sample[0] <= hi]
    if selected:
        traces["device_samples"] = {
            "count": len(selected),
            "peak_vram_MiB": max(sample[0] for sample in selected),
            "mean_gpu_utilization_percent": mean(sample[1] for sample in selected),
            "mean_memory_controller_busy_percent": mean(sample[2] for sample in selected),
        }
    return traces


def nvml_samples(path):
    if path is None:
        return []
    samples = []
    with path.open(newline="") as source:
        for stamp, vram, gpu, memory, *_ in csv.reader(source):
            try:
                time = datetime.strptime(stamp.strip(), "%Y/%m/%d %H:%M:%S.%f").timestamp()
                samples.append((round(time * NANOSECONDS), int(vram), int(gpu), int(memory)))
            except ValueError:
                continue
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("runtime_log", type=Path)
    parser.add_argument(
        "--gpu-samples", type=Path,
        help="nvidia-smi CSV: timestamp, memory.used, utilization.gpu, utilization.memory",
    )
    args = parser.parse_args()
    log = args.runtime_log.read_text()
    if "CUPTI dropped" in log:
        raise SystemExit("CUPTI reported dropped records")
    sizes = re.findall(r"^prompt_tokens=(\d+) generated_tokens=(\d+)\b", log, re.MULTILINE)
    if len(sizes) != 1:
        raise SystemExit("expected one complete CLI request")
    prompt_tokens, generated = map(int, sizes[0])
    events = list(events_from(args.trace))
    cuts = sorted(
        e.end for e in events
        if e.kind == "copy" and e.detail == "2" and e.value == VOCAB_SIZE * 4
    )
    if len(cuts) == 0 or len(cuts) not in (generated, generated + 1):
        raise SystemExit(f"unexpected logits copy count {len(cuts)} for {generated} generated tokens")
    first = min(e.start for e in events if e.kind == "kernel" and "rms_norm" in e.detail)
    windows = {
        "startup_reset_and_first_embedding": (min(e.start for e in events), first, None),
        "prefill": (first, cuts[0], prompt_tokens if prompt_tokens <= 32 else None),
    }
    if len(cuts) > 1:
        windows["decode"] = (cuts[0], cuts[-1], 1)
    gpu = nvml_samples(args.gpu_samples)
    output = {
        "prompt_tokens": prompt_tokens,
        "generated_tokens": generated,
        "full_logits_copies": len(cuts),
        "metric_notes": [
            "Activity times are summed per event category. CPU APIs include waits and can overlap GPU work.",
            "Prefill and decode windows exclude CLI tokenization, first embedding and final host token selection.",
            "Only complete events inside each window are summed; boundary API timings can be omitted.",
            "H2D throughput is transfer throughput over active copy time. NVML memory busy is utilization, not DRAM bandwidth.",
            "Large pread counts calls of 1 MiB and above only. This includes page-cache hits and is not physical disk throughput.",
            "Expert-sized transfer attribution is by exact size. Startup matches can include other weights.",
            "Within request phases the production source reads and transfers expert slices at the matching sizes.",
            "Current production D2D copies are K and V writes. GQA folds QK, softmax, AV and KV reads into one kernel.",
            "CPU Top-K windows use the fixed route-table sizes of a single 32-token-or-shorter prefill chunk or one decode row.",
            "CUDA allocation and free counts are API activity records and can cover both driver and runtime calls.",
        ],
        "phases": {
            name: summarize([e for e in events if lo <= e.start and e.end <= hi], lo, hi, rows, gpu)
            for name, (lo, hi, rows) in windows.items()
        },
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
