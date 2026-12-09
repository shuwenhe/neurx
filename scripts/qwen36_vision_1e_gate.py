#!/usr/bin/env python3
"""Run real-weight Layer 0 integration; fail closed while numerical checks are incomplete."""
import argparse,json,pathlib,re,subprocess,sys,os
ROOT=pathlib.Path(__file__).resolve().parents[1];OUT=pathlib.Path('/tmp/neurx_vision_phase1_2_closure/layer0_gate')
def run(args): return subprocess.run(args,cwd=ROOT,text=True,capture_output=True)
def main():
 p=argparse.ArgumentParser();p.add_argument('--model',default='/app/shuwen/model/Qwen3.6-35B-A3B');a=p.parse_args();OUT.mkdir(parents=True,exist_ok=True)
 flags=['nvcc','-std=c++17','-O2','-lineinfo','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89'];common=['backend/platform/cuda/qwen35_vision_block.cu','backend/platform/cuda/qwen35_vision_attention.cu','backend/platform/cuda/qwen35_vision_norm.cu','backend/platform/cuda/qwen35_vision_mlp.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas']
 for name in ('layer0','negative'):
  r=run(flags+[f'test/native-construction/qwen36_vision_1e_{name}.cu']+common+['-o',str(OUT/('gate_'+name))]);(OUT/f'gate_{name}_build.log').write_text(r.stdout+r.stderr)
  if r.returncode: print('FAIL: build',name,file=sys.stderr);return 1
 r=run(flags+['test/native-construction/qwen36_vision_observer.cu']+common+['-o',str(OUT/'gate_observer')]);(OUT/'gate_observer_build.log').write_text(r.stdout+r.stderr)
 if r.returncode: print('FAIL: build observer',file=sys.stderr);return 1
 r=run(['python3','scripts/qwen36_vision_raw_extract.py',a.model,str(OUT/'raw')]);(OUT/'raw_extract.log').write_text(r.stdout+r.stderr)
 if r.returncode: print('FAIL: checkpoint raw extraction',file=sys.stderr);return 1
 os.environ['NEURX_VISION_RAW_AUDIT']=str(OUT/'raw')
 r=run([str(OUT/'gate_observer'),a.model]);(OUT/'gate_observer.log').write_text(r.stdout+r.stderr)
 observer_ok=r.returncode==0 and 'observed_tensors=12 mismatch=0 output_equal=1' in r.stdout
 structural=run(['python3','scripts/qwen36_vision_structural_negative.py']);(OUT/'structural.log').write_text(structural.stdout+structural.stderr)
 tests=[{'test_case':'production_observer_weight_readback','acceptance_status':'PASS' if observer_ok else 'FAIL','acceptance_scope':'12 tensors: independent checkpoint raw bytes versus binding and device, 2x2; all four grids not included in gate'}];fail=not observer_ok or structural.returncode!=0
 for gh,gw in ((2,2),(2,4),(4,2),(4,4),(8,8)):
  for seed in (1,2):
   r=run([str(OUT/'gate_layer0'),a.model,str(gh),str(gw),str(seed)]);(OUT/f'gate_{gh}_{gw}_{seed}.log').write_text(r.stdout+r.stderr)
   rows=re.findall(r'reference=(\S+) elements=(\d+) max_abs=([\deE.+-]+) rmse=([\deE.+-]+) mean_abs=([\deE.+-]+) max_rel=(\S+) nonfinite=(\d+) worst_index=(\d+)',r.stdout)
   valid=r.returncode==0 and len(rows)==2 and all(int(z[6])==0 for z in rows) and 'public_block=1' in r.stdout
   if not valid:fail=True
   tests.append({'test_case':f'{gh}x{gw}_seed{seed}','operator':'production_layer0_block','input_shape':[gh*gw,1152],'reference_type':'independent_fp64_and_bf16_round_fp64_accum','measurements':[{'reference':z[0],'elements':int(z[1]),'max_abs_error':float(z[2]),'rmse':float(z[3]),'mean_abs_error':float(z[4]),'max_relative_error':z[5],'nonfinite_count':int(z[6]),'worst_index':int(z[7])} for z in rows],'acceptance_status':'NOT VERIFIED' if valid else 'FAIL','acceptance_scope':'full output only; numerical stage contract and full structural controls missing'})
 tests.append({'test_case':'seven_production_structural_faults','acceptance_status':'PASS' if structural.returncode==0 else 'FAIL','acceptance_scope':'fixed 2x4 seed1 BF16 relative-L2 screening'})
 r=run([str(OUT/'gate_negative'),a.model]);(OUT/'gate_negative.log').write_text(r.stdout+r.stderr);neg=r.returncode==0 and 'structural_rejections=3 expected=3' in r.stdout
 if not neg:fail=True
 tests.append({'test_case':'invalid_layer_grid_shape','operator':'production_block','acceptance_status':'PASS' if neg else 'FAIL','acceptance_scope':'three invalid-argument rejection checks'})
 result={'tests':tests,'attention_projection_root_cause':'NOT VERIFIED','full_layer0_functional_integration':'NOT VERIFIED','full_layer0_numerical_acceptance':'NOT VERIFIED','production_device_readback':'NOT VERIFIED','integrated_negative_controls':'NOT VERIFIED','text_inference_regression':'NOT VERIFIED','phase_1_2_readiness':'BLOCKED','layer0_full_acceptance':'NOT VERIFIED','phase_1_2_functional_readiness':'BLOCKED','functional_integration':'NOT VERIFIED','numerical_acceptance':'FAIL' if fail else 'NOT VERIFIED','production_block_interface':'NOT VERIFIED','production_residual':'NOT VERIFIED','weight_binding':'NOT VERIFIED','negative_controls':'NOT VERIFIED','cuda_memory_safety':'NOT VERIFIED','performance_baseline':'NOT VERIFIED','overall':'FAIL' if fail else 'NOT VERIFIED'}
 (OUT/'acceptance.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return 1 if fail else 2
if __name__=='__main__':sys.exit(main())
