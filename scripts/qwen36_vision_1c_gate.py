#!/usr/bin/env python3
"""Run partial independent vision kernel checks; unresolved stages fail closed."""
import argparse
import json
import pathlib
import re
import subprocess
import sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path('/tmp/neurx_vision_phase1_1c3')
def call(args):
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model', default='/app/shuwen/model/Qwen3.6-35B-A3B')
    a=p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    binary=OUT/'gate_probe'
    build=call(['nvcc','-std=c++17','-O2','-lineinfo','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89','test/native-construction/qwen36_vision_1c_rope_attention.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas','-o',str(binary)])
    (OUT/'gate_build.log').write_text(build.stdout+build.stderr)
    if build.returncode:
        print('FAIL: build failed',file=sys.stderr);return 1
    positive=call([str(binary),a.model]);(OUT/'gate_run.log').write_text(positive.stdout+positive.stderr)
    negatives={}
    for fault in ('position','transpose','scale','mask','head'):
        r=call([str(binary),a.model,fault]);(OUT/f'gate_negative_{fault}.log').write_text(r.stdout+r.stderr)
        negatives[fault]=r.returncode==1 and 'partial_scope_status=FAIL' in r.stdout
    ok=positive.returncode==0 and 'partial_scope_status=PASS' in positive.stdout and all(negatives.values())
    measurements=re.findall(r'stage=(\S+) elements=(\d+) max_abs=([\deE.+-]+) rmse=([\deE.+-]+) mean_abs=([\deE.+-]+) max_rel=(\S+) nonfinite=(\d+)',positive.stdout)
    if len(measurements)!=10: ok=False
    max_abs=max((float(m[2]) for m in measurements),default=None)
    max_rmse=max((float(m[3]) for m in measurements),default=None)
    result={'measurements':[{'operator':m[0],'elements':int(m[1]),'max_abs_error':float(m[2]),'rmse':float(m[3]),'mean_abs_error':float(m[4]),'max_relative_error':m[5],'nonfinite_count':int(m[6])} for m in measurements], 'tests':[{'test_case':'five_grids_fixed_qkv','operator':'rope_attention_kernels','input_shape':'2x2,2x4,4x2,4x4,8x8;16 heads','reference_type':'independent_cpu_bf16_semantic','max_abs_error':max_abs,'rmse':max_rmse,'nonfinite_count':sum(int(m[6]) for m in measurements),'acceptance_status':'PASS' if ok else 'FAIL','acceptance_scope':'fixed synthetic input and pre-projection kernels only'}, {'test_case':'full_independent_chain','operator':'attention_with_output_projection','input_shape':None,'reference_type':None,'max_abs_error':None,'rmse':None,'nonfinite_count':None,'acceptance_status':'NOT VERIFIED','acceptance_scope':'real-weight output projection exercised; stage coverage and independent FP64 chain incomplete'}], 'negative_controls':negatives,'overall':'NOT VERIFIED' if ok else 'FAIL'}
    shared=['backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas']
    flags=['nvcc','-std=c++17','-O2','-lineinfo','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89']
    full=OUT/'gate_full'; analytic=OUT/'gate_analytical'; extreme=OUT/'gate_extreme'
    for source,binary,args in [('test/native-construction/qwen36_vision_1c2_full_attention.cu',full,shared),('test/native-construction/qwen36_vision_1c2_analytical.cu',analytic,['backend/platform/cuda/qwen35_vision_patch.cu','-lcublas']),('test/native-construction/qwen36_vision_1c3_extreme.cu',extreme,['backend/platform/cuda/qwen35_vision_patch.cu','-lcublas'])]:
        compiled=call(flags+[source]+args+['-o',str(binary)])
        (OUT/(binary.name+'_build.log')).write_text(compiled.stdout+compiled.stderr)
        if compiled.returncode: ok=False
    if ok:
        r=call([str(analytic)]);(OUT/'gate_analytical.log').write_text(r.stdout+r.stderr); analytic_ok=r.returncode==0 and r.stdout.count('mismatch=0')==6
        ex=call([str(extreme)]);(OUT/'gate_extreme.log').write_text(ex.stdout+ex.stderr);extreme_ok=ex.returncode==0 and ex.stdout.count('mismatch=0')==3
        full_checks=[]
        full_measurements=[]
        for mode in ('normal','pattern2'):
            r=call([str(full),a.model]+([] if mode=='normal' else [mode]));(OUT/f'gate_full_{mode}.log').write_text(r.stdout+r.stderr)
            full_checks.append(r.returncode==0 and r.stdout.count('conditional_projection_bound_exceed=0 conditional_chain_bound_exceed=0')==5)
            full_measurements.extend(re.findall(r'stage=independent_full_chain elements=(\d+) max_abs=([\deE.+-]+) rmse=([\deE.+-]+) mean_abs=([\deE.+-]+) max_rel=(\S+) nonfinite=(\d+)',r.stdout))
        for fault in ('proj_layout','proj_bias'):
            r=call([str(full),a.model,fault]);(OUT/f'gate_negative_{fault}.log').write_text(r.stdout+r.stderr);negatives[fault]=r.returncode==1 and 'partial_scope_status=FAIL' in r.stdout
        public=OUT/'gate_public'
        built=call(flags+['test/native-construction/qwen36_vision_1c3_public.cu']+shared+['-o',str(public)])
        (OUT/'gate_public_build.log').write_text(built.stdout+built.stderr)
        public_result=call([str(public),a.model]) if built.returncode==0 else built
        (OUT/'gate_public.log').write_text(public_result.stdout+public_result.stderr)
        public_ok=built.returncode==0 and public_result.returncode==0 and public_result.stdout.count('mismatch=0')==5 and 'invalid_grid_rejected=1' in public_result.stdout
        ok=ok and analytic_ok and extreme_ok and all(full_checks) and len(full_measurements)==10 and negatives['proj_layout'] and negatives['proj_bias'] and public_ok
        if len(full_measurements)==10:
            result['tests'][1].update({'input_shape':'five grids, two modes','reference_type':'cpu_bf16_semantic_vs_production_kernels','max_abs_error':max(float(m[1]) for m in full_measurements),'rmse':max(float(m[2]) for m in full_measurements),'mean_abs_error':max(float(m[3]) for m in full_measurements),'nonfinite_count':sum(int(m[5]) for m in full_measurements),'bound_violation_count':0 if all(full_checks) else None})
        result['tests'].append({'test_case':'public_entry','operator':'qwen35_vision_attention','input_shape':'five grids; identity QKV; real projection','reference_type':'separate_production_kernel_calls','max_abs_error':0 if public_ok else None,'rmse':0 if public_ok else None,'mean_abs_error':0 if public_ok else None,'nonfinite_count':0 if public_ok else None,'bound_violation_count':0 if public_ok else None,'acceptance_status':'PASS' if public_ok else 'FAIL','acceptance_scope':'fixed identity QKV and two-by-two merge'})
        result['tests'].append({'test_case':'extreme_attention','operator':'attention','input_shape':'4 tokens;16 heads','reference_type':'hand_written','max_abs_error':0 if extreme_ok else None,'rmse':0 if extreme_ok else None,'mean_abs_error':0 if extreme_ok else None,'nonfinite_count':0 if extreme_ok else None,'bound_violation_count':0 if extreme_ok else None,'acceptance_status':'PASS' if extreme_ok else 'FAIL','acceptance_scope':'dominant mixed and equal negative/positive scores'})
        result['tests'].append({'test_case':'analytical_attention','operator':'attention','input_shape':'1 and 4 tokens;16 heads','reference_type':'hand_written','max_abs_error':0 if analytic_ok else None,'rmse':0 if analytic_ok else None,'nonfinite_count':0 if analytic_ok else None,'acceptance_status':'PASS' if analytic_ok else 'FAIL','acceptance_scope':'uniform,constant V,noncausal and head isolation'})
        result['tests'].append({'test_case':'real_projection_diagnostics','operator':'output_projection','input_shape':'five grids, two modes','reference_type':'cpu_fp64_conditional_bound','max_abs_error':max((float(m[1]) for m in full_measurements),default=None),'rmse':max((float(m[2]) for m in full_measurements),default=None),'mean_abs_error':max((float(m[3]) for m in full_measurements),default=None),'nonfinite_count':sum(int(m[5]) for m in full_measurements),'bound_violation_count':0 if all(full_checks) else None,'acceptance_status':'NOT VERIFIED','acceptance_scope':'projection executed with real weights; summary includes propagated full-chain error; conditional cuBLAS model unverified'})
    result['overall']='NOT VERIFIED' if ok else 'FAIL'
    (OUT/'acceptance.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return 2 if ok else 1
if __name__=='__main__':sys.exit(main())
