#!/usr/bin/env python3
"""Run the partial real-weight MLP diagnostic without conflating it with acceptance."""
import argparse
import json
import pathlib
import re
import subprocess
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path('/tmp/neurx_vision_phase1_1d2')
def run(args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',default='/app/shuwen/model/Qwen3.6-35B-A3B')
    args=parser.parse_args(); OUT.mkdir(parents=True,exist_ok=True)
    flags=['nvcc','-std=c++17','-O2','-lineinfo','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89']
    builds=[('chain',['test/native-construction/qwen36_vision_1d_mlp_chain.cu','backend/platform/cuda/qwen35_vision_norm.cu','backend/platform/cuda/qwen35_vision_mlp.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas']),('gelu',['test/native-construction/qwen36_vision_1d_gelu.cu','backend/platform/cuda/qwen35_vision_patch.cu','-lcublas'])]
    for name,sources in builds:
        result=run(flags+sources+['-o',str(OUT/('gate_'+name))]);(OUT/('gate_'+name+'_build.log')).write_text(result.stdout+result.stderr)
        if result.returncode:
            print('FAIL: build '+name,file=sys.stderr);return 1
    gelu=run([str(OUT/'gate_gelu')]);(OUT/'gate_gelu.log').write_text(gelu.stdout+gelu.stderr)
    gelu_ok=gelu.returncode==0 and 'cases=16 mismatch=0 properties=1' in gelu.stdout
    tests=[{'test_case':'gelu_fixed_inputs','operator':'gelu_tanh','input_shape':[16],'reference_type':'fp64_math','max_abs_error':None,'rmse':None,'nonfinite_count':0 if gelu_ok else None,'acceptance_status':'PASS' if gelu_ok else 'FAIL','acceptance_scope':'16 inputs under approximate BF16 quantization bound'}]
    fail=not gelu_ok
    for n in (4,8,16,64):
        for seed in (1,2):
            res=run([str(OUT/'gate_chain'),args.model,str(n),str(seed)]);(OUT/f'gate_chain_{n}_{seed}.log').write_text(res.stdout+res.stderr)
            matches=re.findall(r'stage=(\S+) shape=(\d+) max_abs=([\deE.+-]+) rmse=([\deE.+-]+) mean_abs=([\deE.+-]+) max_rel=(\S+) nonfinite=(\d+)',res.stdout)
            valid=res.returncode==0 and len(matches)==6 and all(int(m[6])==0 for m in matches)
            if not valid: fail=True
            tests.append({'test_case':f'chain_{n}_{seed}','operator':'norm2_mlp_residual','input_shape':[n,1152],'reference_type':'fp64_math_and_bf16_round_fp64_accum','measurements':[{'stage':m[0],'max_abs_error':float(m[2]),'rmse':float(m[3]),'mean_abs_error':float(m[4]),'max_relative_error':m[5],'nonfinite_count':int(m[6])} for m in matches], 'acceptance_status':'NOT VERIFIED' if valid else 'FAIL','acceptance_scope':'missing stage isolation, negative controls, complete contract and safety matrix'})
    residual=run(['g++','-std=c++17','-O2','-ffp-contract=off','test/native-construction/qwen36_vision_1d2_residual.cpp','-o',str(OUT/'gate_residual')])
    (OUT/'gate_residual_build.log').write_text(residual.stdout+residual.stderr)
    rr=run([str(OUT/'gate_residual')]) if residual.returncode==0 else residual
    (OUT/'gate_residual.log').write_text(rr.stdout+rr.stderr)
    residual_ok=rr.returncode==0 and 'cases=8 failures=0' in rr.stdout
    tests.append({'test_case':'residual_analytical','operator':'residual_host','input_shape':[8],'reference_type':'hand_authored_bf16_bits','acceptance_status':'PASS' if residual_ok else 'FAIL','acceptance_scope':'host residual rounding only'})
    fail |= not residual_ok
    shared=['backend/platform/cuda/qwen35_vision_norm.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas']
    for name,src,extras in [('trace','test/native-construction/qwen36_vision_1d2_trace.cu',[]),('negative','test/native-construction/qwen36_vision_1d2_negative.cu',['backend/platform/cuda/qwen35_vision_mlp.cu'])]:
        comp=run(flags+[src]+extras+shared+['-o',str(OUT/('gate_'+name))]);(OUT/('gate_'+name+'_build.log')).write_text(comp.stdout+comp.stderr)
        if comp.returncode: print('FAIL: '+name+' build',file=sys.stderr);return 1
    controls={}
    for fault in ('epsilon','fc1_layout','fc1_bias','activation','fc2_layout','fc2_bias','residual'):
        res=run([str(OUT/'gate_negative'),args.model,fault]);(OUT/f'gate_negative_{fault}.log').write_text(res.stdout+res.stderr)
        m=re.search(r'mismatched_elements=(\d+)',res.stdout);controls[fault]=res.returncode==1 and bool(m) and int(m.group(1))>0
    fail |= not all(controls.values())
    tests.append({'test_case':'negative_controls','operator':'cpu_reference_mutation','input_shape':[1,1152],'reference_type':'unmodified_cpu_chain','controls':controls,'acceptance_status':'PASS' if all(controls.values()) else 'FAIL','acceptance_scope':'CPU-only injected reference errors; production gate coverage incomplete'})
    for n,seed in ((16,1),(64,1),(64,2)):
        res=run([str(OUT/'gate_trace'),args.model,str(n),str(seed)]);(OUT/f'gate_trace_{n}_{seed}.log').write_text(res.stdout+res.stderr)
        m=re.search(r'worst=(\d+) token=(\d+) channel=(\d+) error=([\deE.+-]+) trace_vs_public=(\d+)',res.stdout)
        valid=res.returncode==0 and bool(m) and int(m.group(5))==0 and res.stdout.count('nonfinite=0')>=6
        fail |= not valid
        tests.append({'test_case':f'isolation_{n}_{seed}','operator':'fc1_gelu_fc2','input_shape':[n,1152],'reference_type':'same_input_fp64_accum_bf16_round','max_abs_error':float(m.group(4)) if m else None,'worst_index':int(m.group(1)) if m else None,'acceptance_status':'NOT VERIFIED' if valid else 'FAIL','acceptance_scope':'diagnostic; no complete operator contract or production internal trace'})
    result={'tests':tests,'numerical_acceptance':'FAIL' if fail else 'NOT VERIFIED','structural_acceptance':'NOT VERIFIED','memory_safety':'NOT VERIFIED','performance_measurement':'NOT VERIFIED','remaining_acceptance_debt':['independent cuBLAS pre-round and exact FP32 contracts','production block residual and actual device readback','full sanitizer matrix','performance baseline'],'overall':'FAIL' if fail else 'NOT VERIFIED'}
    (OUT/'acceptance.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return 1 if fail else 2
if __name__=='__main__':sys.exit(main())
