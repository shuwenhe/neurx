#!/usr/bin/env python3
"""Conservative partial acceptance gate: unresolved requirements return NOT VERIFIED."""
import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path('/tmp/neurx_vision_phase1_1b5')

def run(command):
    return subprocess.run(command, cwd=ROOT, text=True, capture_output=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default=str(OUT / 'acceptance.json'))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    build = run(['nvcc', '-std=c++17', '-O2', '-lineinfo', '-U_FORTIFY_SOURCE', '-D_FORTIFY_SOURCE=0', '-arch=sm_89', 'test/native-construction/qwen36_vision_b5_bf16_oracle.cu', '-o', str(OUT / 'bf16_gate')])
    (OUT / 'gate_build.log').write_text(build.stdout + build.stderr)
    if build.returncode:
        print('FAIL: BF16 oracle build failed', file=sys.stderr)
        return 1
    positive = run([str(OUT / 'bf16_gate')])
    negative = run([str(OUT / 'bf16_gate'), '--negative'])
    (OUT / 'gate_positive.log').write_text(positive.stdout + positive.stderr)
    (OUT / 'gate_negative.log').write_text(negative.stdout + negative.stderr)
    positive_ok = positive.returncode == 0 and 'cases=20 failures=0' in positive.stdout
    negative_ok = negative.returncode == 1 and 'pos_normal' in negative.stdout and 'failures=1' in negative.stdout
    oracle_status = 'PASS' if positive_ok and negative_ok else 'FAIL'
    result = {'scope': '20 explicit FP32-to-BF16 cases; NaN classification, not payload', 'tests': [
        {'test_case':'bf16_explicit_oracle','operator':'bf16_rne','input_shape':[20], 'reference_type':'hand_authored_bits','max_abs_error':None,'rmse':None,'bound_violation_count':None,'rounding_violation_count':0 if positive_ok else None,'nonfinite_count':None,'device_readback_mismatch':None,'acceptance_status':oracle_status},
        *[{'test_case':name,'operator':name,'input_shape':None,'reference_type':None,'max_abs_error':None,'rmse':None,'bound_violation_count':None,'rounding_violation_count':None,'nonfinite_count':None,'device_readback_mismatch':None,'acceptance_status':'NOT VERIFIED'} for name in ('norm1','qkv','production_device_readback','negative_controls_full','cuda_memory_safety_full','text_inference_regression','full_layer0')]], 'overall':'NOT VERIFIED' if oracle_status == 'PASS' else 'FAIL'}
    output = pathlib.Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    return 2 if result['overall'] == 'NOT VERIFIED' else 1 if result['overall'] == 'FAIL' else 0

if __name__ == '__main__':
    sys.exit(main())
