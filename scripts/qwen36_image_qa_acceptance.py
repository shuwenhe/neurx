#!/usr/bin/env python3
"""Run image QA cases using existing Phase 5.1 fixtures and the native binary."""
import argparse
import json
import re
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path('/tmp/qwen36_phase51')
COLOR_PROMPT = 'What is the dominant color in this image? Answer with one word.'
OCR_PROMPT = 'Read the text exactly as shown in the image.'


def cer(reference, prediction):
    """Character-level Levenshtein distance divided by reference length."""
    if not reference:
        return 0.0 if not prediction else float('inf')
    row = list(range(len(prediction) + 1))
    for i, a in enumerate(reference, 1):
        nxt = [i]
        for j, b in enumerate(prediction, 1):
            nxt.append(min(nxt[-1] + 1, row[j] + 1, row[j-1] + (a != b)))
        row = nxt
    return row[-1] / len(reference)


def normalize(text):
    return ' '.join(text.upper().split())


def ocr_metrics(reference, stdout):
    # The native CLI appends exactly one transport newline after generation.
    raw = stdout.removesuffix('\n')
    normalized = normalize(raw)
    return {'ground_truth': reference, 'raw_output': raw,
            'normalized_output': normalized,
            'raw_exact_match': reference == raw,
            'normalized_exact_match': normalize(reference) == normalized,
            'raw_cer': cer(reference, raw),
            'normalized_cer': cer(normalize(reference), normalized)}


def stop_reason(stderr, max_tokens, exit_code):
    counts = re.findall(r'\bgenerated_tokens=(\d+)\b', stderr)
    if exit_code != 0 or len(counts) != 1:
        return 'unknown'
    count = int(counts[0])
    if count == max_tokens:
        return 'length'
    if count < max_tokens:
        return 'eos'
    return 'unknown'


def blocking_processes(processes, ignored_pids):
    # Only explicit exceptions for graphics/compute desktop clients are allowed.
    desktop_clients = {'/usr/libexec/gnome-remote-desktop-daemon'}
    return [p for p in processes if p['type'] in ('C', 'C+G') and
            not (p['pid'] in ignored_pids and p['type'] == 'C+G'
                 and p['name'] in desktop_clients)]


def parse_gpu_processes(xml_text):
    gpu = ET.fromstring(xml_text).find('gpu')
    if gpu is None:
        raise ValueError('GPU missing from nvidia-smi output')
    rows = []
    for entry in gpu.findall('./processes/process_info'):
        mem = entry.findtext('used_memory', 'N/A').split()[0]
        rows.append({'pid': int(entry.findtext('pid')), 'type': entry.findtext('type'),
                     'name': entry.findtext('process_name'),
                     'memory_mib': int(mem) if mem.isdecimal() else None})
    return rows


def cases():
    result = []
    for color in ('black', 'blue', 'green', 'red', 'white', 'yellow'):
        result.append(dict(id='color_' + color, image=str(ASSETS / ('color_' + color + '.png')), prompt=COLOR_PROMPT, expected=color))
    for i, expected in enumerate(('BLUE 42', 'HELLO WORLD', '123456', 'NEURX AI', 'QWEN 3.6'), 1):
        result.append(dict(id='ocr_' + str(i), image=str(ASSETS / ('ocr_' + str(i) + '_' + expected.replace(' ', '_') + '.png')), prompt=OCR_PROMPT, expected=expected))
    for name in ('cat', 'dog', 'car', 'fruit', 'interior', 'outdoor'):
        for i, prompt in enumerate(('What objects are in this picture?', 'Describe the scene.', 'What is the main object?'), 1):
            result.append(dict(id=f'photo_{name}_{i}', image=str(ASSETS / 'photos' / (name + '.jpg')), prompt=prompt))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', type=Path, default=ROOT.parent / 'model/Qwen3.6-35B-A3B')
    p.add_argument('--binary', type=Path, default=ROOT / 'artifact/build/qwen35_native/qwen35_vision_chat')
    p.add_argument('--output-dir', type=Path, default=Path('/tmp/neurx_qwen36_acceptance'))
    p.add_argument('--max-pixels', type=int, default=65536)
    p.add_argument('--max-new-tokens', type=int, default=32)
    p.add_argument('--min-free-mib', type=int, default=14000, help='Minimum free GPU memory before each case')
    p.add_argument('--ignore-compute-pid', action='append', type=int, default=[], help='Exclude a known desktop GPU client PID from admission checks; repeatable')
    p.add_argument('--test-filter', default='', help='Substring of case ID')
    p.add_argument('--list-tests', action='store_true')
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--resume', action='store_true', help='Skip successful cases already in output directory')
    args = p.parse_args(argv)
    selected = [c for c in cases() if args.test_filter.lower() in c['id'].lower()]
    if not selected:
        p.error('no tests match filter')
    if args.list_tests or args.dry_run:
        print(json.dumps(selected, indent=2))
        return 0
    if not 65536 <= args.max_pixels <= 262144 or args.max_new_tokens <= 0 or args.min_free_mib <= 0:
        p.error('invalid pixel, token, or memory limit')
    if args.output_dir.resolve() == ASSETS.resolve() or ASSETS.resolve() in args.output_dir.resolve().parents:
        p.error('output directory must not be within the existing Phase 5.1 directory')
    output = args.output_dir / 'results.json'
    if output.exists() and not args.resume:
        p.error('results already exist; use --resume or a new output directory')
    results = json.loads(output.read_text()) if output.exists() else []
    completed = {r['id'] for r in results if r['exit_code'] == 0}
    for case in selected:
        if args.resume and case['id'] in completed:
            continue
        if not Path(case['image']).is_file():
            print('missing image: ' + case['image'], file=sys.stderr)
            return 1
        try:
            memory = subprocess.run(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], capture_output=True, text=True, check=True)
            free = int(memory.stdout.strip().splitlines()[0])
            listing = subprocess.run(['nvidia-smi', '-q', '-x'], capture_output=True, text=True, check=True)
            processes = parse_gpu_processes(listing.stdout)
        except (OSError, subprocess.CalledProcessError, ValueError, IndexError, ET.ParseError) as exc:
            print(f'GPU admission check failed: {exc}', file=sys.stderr)
            return 1
        active = blocking_processes(processes, args.ignore_compute_pid)
        if free < args.min_free_mib or active:
            print(f'GPU admission rejected: free={free} MiB, required={args.min_free_mib} MiB; blocking processes={active}', file=sys.stderr)
            return 1
        cmd = [sys.executable, str(ROOT / 'scripts/qwen35_image_chat.py'), case['image'], '--model', str(args.model), '--binary', str(args.binary), '--max-pixels', str(args.max_pixels), '--max-new-tokens', str(args.max_new_tokens)]
        start = time.monotonic()
        run = subprocess.run(cmd, cwd=ROOT, input=case['prompt'] + '\n', capture_output=True, text=True)
        result = dict(case, exit_code=run.returncode, stdout=run.stdout, stderr=run.stderr, wall_s=time.monotonic()-start)
        result['stop_reason'] = stop_reason(run.stderr, args.max_new_tokens, run.returncode)
        if case['id'].startswith('ocr_'):
            result.update(ocr_metrics(case['expected'], run.stdout))
        results.append(result)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        tmp = output.with_suffix('.tmp')
        tmp.write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n')
        tmp.replace(output)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        if run.returncode:
            return run.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main())
