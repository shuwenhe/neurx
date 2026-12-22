#!/usr/bin/env python3
"""Conservative lexical CUDA submission inventory; not a call-graph proof."""
import argparse
import csv
import hashlib
import io
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / 'reports/phase5_runtime_safety/phase51448_evidence/build.sh'
OUT = ROOT / 'reports/phase5_runtime_safety/phase51448_evidence/submission-inventory.csv'
PATTERNS = {
    'kernel_launch': re.compile(r'<<<'),
    'async_memory': re.compile(r'\b(?:cudaMemcpy\w*Async|cudaMemset\w*Async|cuMemcpy\w*Async)\s*\('),
    'sync_memory': re.compile(r'\b(?:cudaMemcpy(?:2D|3D|ToSymbol|FromSymbol)?|cudaMemset(?:2D|3D)?|cuMemcpy(?:HtoD|DtoH|DtoD)?)\s*\('),
    'stream_ordered_allocation': re.compile(r'\b(?:cudaMallocAsync|cudaFreeAsync|cudaMallocFromPoolAsync|cuMemAllocAsync|cuMemFreeAsync)\s*\('),
    'runtime_launch': re.compile(r'\b(?:cudaLaunchKernel|cudaLaunchCooperativeKernel|cuLaunchKernel|cuLaunchKernelEx)\s*\('),
    'host_callback': re.compile(r'\b(?:cudaLaunchHostFunc|cudaStreamAddCallback|cuLaunchHostFunc)\s*\('),
    'blas_call': re.compile(r'\b(?:cublas|cublasLt|cublasGemm)\w*\s*\('),
    'graph_launch': re.compile(r'\b(?:cudaGraphLaunch|cuGraphLaunch)\s*\('),
    'other_gpu_library': re.compile(r'\b(?:cudnn|cufft|cusparse|cusolver)\w*\s*\('),
}

def inventory():
    build = BUILD.read_text()
    linked = set(re.findall(r'(?:backend|src)/[\w./-]+\.(?:cu|cpp|c)', build))
    rows = []
    all_sources = []
    for directory in ('backend', 'src'):
        for path in sorted((ROOT / directory).rglob('*')):
            if path.suffix in ('.cu', '.cuh', '.cpp', '.cc', '.c', '.h', '.hpp'):
                all_sources.append(path)
    tree = hashlib.sha256()
    for path in all_sources:
        rel = path.relative_to(ROOT).as_posix()
        tree.update(rel.encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())
    source_tree_sha256 = tree.hexdigest()
    for directory in ('backend', 'src'):
        for path in sorted((ROOT / directory).rglob('*')):
            if path.suffix not in ('.cu', '.cuh', '.cpp', '.cc', '.c', '.h', '.hpp'):
                continue
            rel = path.relative_to(ROOT).as_posix()
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            for number, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
                for kind, pattern in PATTERNS.items():
                    if pattern.search(line):
                        # Headers may be included transitively; do not infer non-reachability.
                        scope = ('linked_translation_unit' if rel in linked else
                                 'transitive_header_unresolved' if path.suffix in ('.h','.hpp','.cuh') else
                                 'not_in_recorded_gateway_command')
                        rows.append((rel, number, kind, scope, 'UNRESOLVED', digest, source_tree_sha256, line.strip()))
    buf = io.StringIO(newline='')
    writer = csv.writer(buf, lineterminator='\n')
    writer.writerow(('path', 'line', 'kind', 'build_scope', 'classification', 'source_sha256', 'source_tree_sha256', 'source_line'))
    writer.writerows(rows)
    return buf.getvalue(), len(rows)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data, count = inventory()
    if args.check:
        if not OUT.exists() or OUT.read_text() != data:
            raise SystemExit('inventory is missing or stale')
        print(f'PASS inventory current: {count} candidate lines; semantic classifications unresolved')
    else:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(data)
        print(f'wrote {count} candidate lines to {OUT.relative_to(ROOT)}')

if __name__ == '__main__':
    main()
