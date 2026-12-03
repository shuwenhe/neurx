"""Run isolated, fixed-token Qwen3.6 CUDA cases with device-wide telemetry."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import time


PREFILL_LENGTHS = (32, 128, 512, 1024, 1900, 2047)
DECODE_LENGTHS = (8, 32, 64, 128)
SEED_PROMPT = (
    "Write a detailed explanation of how a seed grows into a tree, "
    "in five complete sentences."
)
DECODE_PROMPT = (
    "Write a detailed explanation of how a seed grows into a tree, "
    "in seven complete sentences, please."
)


def prepare_prompts(model, directory):
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(model / "tokenizer.json"))
    prefix = "<|im_start|>user\n"
    suffix = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"

    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=False).ids)

    framing = count(prefix) + count(suffix)
    prompts = {
        f"prefill{length}": (length, SEED_PROMPT + " tree" * (length - framing - count(SEED_PROMPT)))
        for length in PREFILL_LENGTHS
    }
    prompts["decode32"] = (32, DECODE_PROMPT)
    directory.mkdir(parents=True, exist_ok=True)
    for name, (length, prompt) in prompts.items():
        actual = framing + count(prompt)
        if actual != length:
            raise ValueError(f"{name}: expected {length} tokens, got {actual}")
        path = directory / f"{name}.txt"
        data = (prompt + "\n").encode("utf-8")
        if path.exists() and path.read_bytes() != data:
            raise ValueError(f"existing fixture differs: {path}")
        path.write_bytes(data)


def parse_metrics(path):
    metrics = {}
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith(("checkpoint_load_s=", "prompt_tokens=")):
            for pair in line.split():
                key, value = pair.split("=")
                metrics[key] = float(value) if key.endswith(("_s", "_per_s")) else int(value)
    if "checkpoint_load_s" in metrics:
        metrics["model_load_s"] = metrics["checkpoint_load_s"] + metrics["weight_binding_s"]
    if metrics.get("prefill_s", 0) > 0:
        metrics["prefill_tokens_per_s"] = metrics["prompt_tokens"] / metrics["prefill_s"]
    return metrics


def parse_gpu(path):
    samples = []
    with path.open() as infile:
        for row in csv.reader(infile):
            try:
                samples.append(tuple(int(field.strip()) for field in row[1:4]))
            except ValueError:
                continue
    if not samples:
        return {"samples": 0}
    vram, activity, memory_activity = zip(*samples)
    return {
        "samples": len(samples),
        "peak_device_vram_mib": max(vram),
        "device_gpu_util_mean_pct": statistics.mean(activity),
        "device_gpu_util_peak_pct": max(activity),
        "device_memory_activity_mean_pct": statistics.mean(memory_activity),
    }


def run_case(args, name, prompt_length, output_length, repetition):
    case = args.output / f"{name}_r{repetition}"
    case.mkdir(parents=True)
    prompt = args.prompts / f"{name.split('_')[0]}.txt"
    cmd = [str(args.binary.resolve()), str(args.model.resolve()), str(output_length)]
    env = os.environ.copy()
    env.pop("NEURX_CHAT_MULTITURN", None)
    env.pop("CUDA_LAUNCH_BLOCKING", None)
    env["CUDA_VISIBLE_DEVICES"] = args.gpu_uuid
    started = datetime.now(timezone.utc).isoformat()
    gpu_csv = case / "gpu.csv"
    stdout = case / "stdout.txt"
    stderr = case / "stderr.log"
    with gpu_csv.open("w") as samples, (case / "nvidia-smi.log").open("w") as smi_log:
        monitor = subprocess.Popen(
            ["nvidia-smi", "--id", args.gpu_id,
             "--query-gpu=timestamp,memory.used,utilization.gpu,utilization.memory,clocks.sm,clocks.mem",
             "--format=csv,noheader,nounits", "--loop-ms=500"],
            stdout=samples, stderr=smi_log,
        )
        begin = time.monotonic()
        try:
            with prompt.open("rb") as stdin, stdout.open("wb") as out, stderr.open("wb") as err:
                result = subprocess.run(cmd, stdin=stdin, stdout=out, stderr=err,
                                        env=env, timeout=args.timeout, check=False)
            exit_code = result.returncode
        except subprocess.TimeoutExpired:
            exit_code = 124
        finally:
            wall_s = time.monotonic() - begin
            monitor.terminate()
            monitor.wait(timeout=10)
    metrics = parse_metrics(stderr)
    status = "PASS" if (exit_code == 0 and metrics.get("prompt_tokens") == prompt_length
                        and metrics.get("generated_tokens") == output_length) else "FAIL"
    gpu = parse_gpu(gpu_csv)
    required = ["model_load_s", "ttft_s", "prefill_s", "prefill_tokens_per_s", "peak_rss_kib"]
    if output_length > 1:
        required.extend(("decode_s", "decode_tokens_per_s"))
    missing = [key for key in required
               if not math.isfinite(metrics.get(key, 0)) or metrics.get(key, 0) <= 0]
    if not gpu["samples"]:
        missing.append("gpu_samples")
    record = {
        "case": name, "repetition": repetition, "status": status, "exit_code": exit_code,
        "started_utc": started, "wall_s": wall_s, "command": cmd,
        "gpu_uuid": args.gpu_uuid, "binary_sha256": args.binary_sha256,
        "missing_measurements": missing,
        "prompt": str(prompt), "prompt_sha256": hashlib.sha256(prompt.read_bytes()).hexdigest(),
        "output_sha256": hashlib.sha256(stdout.read_bytes()).hexdigest(),
        "expected_prompt_tokens": prompt_length, "expected_output_tokens": output_length,
        "metrics": metrics, "gpu": gpu,
    }
    target = case / "result.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(target)
    print(f"{started} {case.name} {status} ({wall_s:.2f} s)", flush=True)
    return status == "PASS" and not missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--prompts", required=True, type=Path)
    parser.add_argument("--prepare-prompts", action="store_true")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--prefill", type=int, choices=PREFILL_LENGTHS, nargs="+")
    parser.add_argument("--decode", type=int, choices=DECODE_LENGTHS, nargs="+")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--first-repetition", type=int, default=1)
    parser.add_argument("--gpu-id", default="0")
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args()
    if args.prepare_prompts:
        prepare_prompts(args.model, args.prompts)
        return
    if not args.binary or not args.output or not (args.prefill or args.decode):
        parser.error("execution needs --binary, --output, and a --prefill or --decode case")
    if args.repeats < 1 or args.first_repetition < 1 or args.timeout < 1:
        parser.error("repetition counts and timeout must be positive")
    args.gpu_uuid = subprocess.check_output(
        ["nvidia-smi", "--id", args.gpu_id, "--query-gpu=uuid", "--format=csv,noheader"],
        text=True,
    ).strip()
    if not args.gpu_uuid.startswith("GPU-") or "\n" in args.gpu_uuid:
        parser.error("--gpu-id must select exactly one physical GPU")
    args.binary_sha256 = hashlib.sha256(args.binary.read_bytes()).hexdigest()
    cases = [(f"prefill{length}", length, 1) for length in args.prefill or ()]
    cases += [(f"decode32_{length}", 32, length) for length in args.decode or ()]
    passed = True
    for name, prompt_length, output_length in cases:
        for repetition in range(args.first_repetition, args.first_repetition + args.repeats):
            passed = run_case(args, name, prompt_length, output_length, repetition) and passed
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
