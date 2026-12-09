#!/usr/bin/env python3
"""Experimental independent continuous propagation; fail closed for full acceptance."""
import json,pathlib,re,subprocess,sys
root=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path('/tmp/neurx_vision_multilayer_integration');out.mkdir(parents=True,exist_ok=True)
model='/app/shuwen/model/Qwen3.6-35B-A3B';binary=out/'gate_multilayer'
cmd=['nvcc','-std=c++17','-O2','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89','test/native-construction/qwen36_vision_multilayer.cu','backend/platform/cuda/qwen35_vision_block.cu','backend/platform/cuda/qwen35_vision_attention.cu','backend/platform/cuda/qwen35_vision_norm.cu','backend/platform/cuda/qwen35_vision_mlp.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas','-o',str(binary)]
b=subprocess.run(cmd,cwd=root,text=True,capture_output=True);(out/'gate_build.log').write_text(b.stdout+b.stderr)
if b.returncode: print('FAIL build');sys.exit(1)
r=subprocess.run([str(binary),model,'2','2','1','27'],cwd=root,text=True,capture_output=True);(out/'gate_run.log').write_text(r.stdout+r.stderr)
lines=[line for line in r.stdout.splitlines() if line.startswith('layer=')];layers=[int(re.search(r'layer=(\d+)',x).group(1)) for x in lines];hashes=[re.search(r'qkv_sha256=([0-9a-f]+)',x).group(1) for x in lines]
ok=r.returncode==0 and layers==list(range(27)) and len(set(hashes))==27 and all('nonfinite=0' in x and x.count('nonfinite=0')==3 for x in lines)
result={'experimental_execution':'COMPLETED' if ok else 'FAIL','layers':len(layers),'unique_qkv_weights':len(set(hashes)),'grid':'2x2','seed':1,'full_numerical_acceptance':'NOT VERIFIED','phase_1_2_functional_readiness':'BLOCKED','note':'Layer 26 large absolute difference requires stage attribution; no numerical thresholds are asserted','final':lines[-1] if lines else None}
(out/'multilayer_gate.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));sys.exit(2 if ok else 1)
