#!/usr/bin/env python3
"""Run isolated production encoder image smoke checks; numerical acceptance is pending."""
import hashlib,importlib.util,json,pathlib,struct,subprocess,sys
from PIL import Image
root=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path('/tmp/neurx_vision_phase1_2_closure/encoder_gate');out.mkdir(parents=True,exist_ok=True);model='/app/shuwen/model/Qwen3.6-35B-A3B';spec=importlib.util.spec_from_file_location('preprocess',root/'src/runtime/model/qwen35_image_preprocess.py');q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
synthetic=out/'synthetic.png';Image.new('RGB',(32,32),(42,128,218)).save(synthetic);images={'synthetic':synthetic,'real':root/'artifact/acceptance/qwen35_vision/text_card.jpg'}
flags=['nvcc','-std=c++17','-O2','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89'];sources=['test/native-construction/qwen36_vision_encoder_integration.cu']+['backend/platform/cuda/'+s for s in ['qwen35_vision_encoder.cu','qwen35_vision_position.cpp','qwen35_vision_block.cu','qwen35_vision_attention.cu','qwen35_vision_merger.cu','qwen35_vision_norm.cu','qwen35_vision_mlp.cu','qwen35_vision_patch.cu']]+['src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp','-lcrypto','-lcublas'];binary=out/'encoder';r=subprocess.run(flags+sources+['-o',str(binary)],cwd=root,capture_output=True,text=True);(out/'build.log').write_text(r.stdout+r.stderr)
if r.returncode:print('FAIL build');sys.exit(1)
results={}
for name,path in images.items():
 with Image.open(path) as im: pixels,(_,gh,gw)=q.preprocess_image(im,min_pixels=1024,max_pixels=1024)
 patch=out/(name+'.patch');patch.write_bytes(struct.pack('<8sIII',b'NQ35VIS1',gh,gw,pixels.shape[1])+pixels.astype('<f4',copy=False).tobytes());r=subprocess.run([str(binary),model,str(patch)],cwd=root,text=True,capture_output=True);(out/(name+'.log')).write_text(r.stdout+r.stderr);results[name]={'image_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'grid':[gh,gw],'preprocessing_min_max_pixels':1024,'process_exit':r.returncode,'output':r.stdout.strip()}
result={'results':results,'experimental_execution':'COMPLETED' if all(x['process_exit']==0 for x in results.values()) else 'FAIL','numerical_acceptance':'NOT VERIFIED','preprocessing':'experimental 32x32; official numerical parity not established'};(out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));sys.exit(2 if result['experimental_execution']=='COMPLETED' else 1)
