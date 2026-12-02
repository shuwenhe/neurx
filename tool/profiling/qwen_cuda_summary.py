"""Summarize the fixed Qwen3.6-35B-A3B 30-token trace fixture."""
import argparse
import bisect
import csv
from datetime import datetime
from collections import Counter

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace")
parser.add_argument("--gpu-samples", help="timestamp, GPU utilization, memory controller utilization")
args = parser.parse_args()
samples = []
if args.gpu_samples:
    with open(args.gpu_samples, newline="") as source:
        for stamp, gpu, memory in csv.reader(source):
            time = datetime.strptime(stamp.strip(), "%Y/%m/%d %H:%M:%S.%f").timestamp()
            samples.append((round(time * 1e9), int(gpu), int(memory)))

rows = []
with open(args.trace, newline="") as source:
    records = list(csv.reader(source))
for event, start, end, correlation, value, detail in records:
    start, end, correlation, value = map(int, (start, end, correlation, value))
    if start and end >= start:
        rows.append((event, start, end, correlation, value, detail))
cuts = sorted(end for event, start, end, correlation, size, kind in rows
              if event == "copy" and size == 248320*4 and kind == "2")
first = min(start for event, start, _, _, _, name in rows
            if event == "kernel" and "rms_norm" in name)
if len(cuts) < 2:
    raise SystemExit("expected at least two complete output copies")
print("output copies", len(cuts))
for phase, lo, hi in (("prefill", first, cuts[0]), ("decode", cuts[0], cuts[-1])):
    selected = [r for r in rows if lo <= r[1] and r[2] <= hi]
    times, calls, sizes = Counter(), Counter(), Counter()
    for event, start, end, correlation, val, detail in selected:
        if event == "kernel":
            name = detail
            groups = ["expert_gate_up", "expert_down_accum", "shared_gate_up", "shared_down",
                      "shared_gate_scalar", "linear_router", "gated_gqa", "normalize_qg",
                      "normalize_k", "partial_rope", "rms_norm", "project", "recurrence", "recurrent",
                      "causal_conv", "conv_step", "norm_gate", "bf16_round_inplace", "cast_hidden"]
            detail = next((g for g in groups if g in name), name)
            if detail == "linear_router":
                detail = "lm_head" if val == 970 else "moe_router"
        elif event == "pread":
            detail = "large reads"
        times[event, detail] += (end - start) / 1e9
        calls[event, detail] += 1
        sizes[event, detail] += val
    print("\n", phase, "span_seconds", (hi-lo)/1e9)
    phase_samples = [(gpu, memory) for stamp, gpu, memory in samples if lo <= stamp <= hi]
    if phase_samples:
        n = len(phase_samples)
        print("gpu_util_percent", sum(gpu for gpu, _ in phase_samples) / n,
              "memory_controller_busy_percent", sum(mem for _, mem in phase_samples) / n,
              "samples", n)
    # Time the interval between the router logits D2H return and the first
    # route table H2D API call. It includes Top-K and host bookkeeping.
    api = {r[3]: (r[1], r[2]) for r in selected if r[0] == "api" and "cudaMemcpy" in r[5]}
    tokens = 30 if phase == "prefill" else 1
    upload_starts = sorted(api[r[3]][0] for r in selected
                           if r[0] == "copy" and r[4] == tokens * 8 * 4 and r[5] == "1" and r[3] in api)
    intervals = []
    for row in selected:
        if row[0] == "copy" and row[4] == tokens * 256 * 4 and row[5] == "2" and row[3] in api:
            end = api[row[3]][1]
            i = bisect.bisect_left(upload_starts, end)
            if i < len(upload_starts):
                intervals.append((upload_starts[i] - end) / 1e9)
    print("host_router_window", sum(intervals), "calls", len(intervals))
    if times["copy", "1"]:
        print("H2D_GB_per_active_second", sizes["copy", "1"] / times["copy", "1"] / 1e9)
    for event in ("pread", "copy", "kernel", "api", "driver"):
        keys = [k for k in times if k[0] == event]
        print(event, "sum", round(sum(times[k] for k in keys), 5), "calls", sum(calls[k] for k in keys))
        for key in sorted(keys, key=lambda k: -times[k])[:17]:
            print(" ", key[1], round(times[key], 5), calls[key], sizes[key] if event in ("pread","copy") else "")
