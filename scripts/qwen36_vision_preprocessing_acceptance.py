#!/usr/bin/env python3
"""Fixed-input independent NumPy layout checks; fast backend parity remains unverified."""
import importlib.util,json,math,pathlib,sys
import numpy as np
from PIL import Image
root=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path('/tmp/neurx_native_multimodal_phase2');out.mkdir(parents=True,exist_ok=True);spec=importlib.util.spec_from_file_location('vision_preprocess',root/'src/runtime/model/qwen35_image_preprocess.py');prod=importlib.util.module_from_spec(spec);spec.loader.exec_module(prod)
def ref(image,minp=65536,maxp=16777216):
 w,h=image.size;fac=32; hh=max(1,round(h/fac))*fac;ww=max(1,round(w/fac))*fac
 if hh*ww>maxp:
  scale=math.sqrt(h*w/maxp);hh=max(fac,math.floor(h/scale/fac)*fac);ww=max(fac,math.floor(w/scale/fac)*fac)
 elif hh*ww<minp:
  scale=math.sqrt(minp/(h*w));hh=math.ceil(h*scale/fac)*fac;ww=math.ceil(w*scale/fac)*fac
 rgb=np.asarray(image.convert('RGB').resize((ww,hh),Image.Resampling.BICUBIC),dtype=np.float32);norm=rgb/np.float32(127.5)-np.float32(1.0);gh,gw=hh//16,ww//16;tokens=[]
 for by in range(0,gh,2):
  for bx in range(0,gw,2):
   for y in range(2):
    for x in range(2):
     patch=norm[(by+y)*16:(by+y+1)*16,(bx+x)*16:(bx+x+1)*16,:];tokens.append(np.concatenate([patch[:,:,c].ravel() for c in range(3) for frame in range(2)]))
 return np.asarray(tokens,dtype=np.float32),(1,gh,gw)
fixtures=[('solid32',Image.new('RGB',(32,32),(255,0,0))),('pattern64',Image.fromarray(np.fromfunction(lambda y,x,c:(x*11+y*7+c*71)%256,(64,64,3),dtype=int).astype('uint8'))),('wide640',Image.open(root/'artifact/acceptance/qwen35_vision/text_card.jpg')),('tall320',Image.open(root/'artifact/acceptance/qwen35_vision/text_card.jpg').transpose(Image.Transpose.ROTATE_90)),('different_channels',Image.new('RGB',(256,256),(19,127,231)))]
results=[];fail=False
for name,im in fixtures:
 actual,grid=prod.preprocess_image(im);expected,eg=ref(im);d=np.abs(actual-expected);ok=grid==eg and actual.shape==expected.shape and np.isfinite(actual).all() and float(d.max())<=2**-22;fail|=not ok
 results.append({'case':name,'source_size':list(im.size),'grid_thw':list(grid),'tokens':grid[1]*grid[2]//4,'shape':list(actual.shape),'max_abs':float(d.max()),'rmse':float(np.sqrt(np.mean(d.astype(np.float64)**2))),'threshold':2**-22,'status':'PASS' if ok else 'FAIL'})
 print(name,results[-1],flush=True)
report={'fixed_fixture_status':'FAIL' if fail else 'PASS','official_fast_resize_parity':'NOT VERIFIED','full_acceptance':'FAIL' if fail else 'NOT VERIFIED','official_reference':'https://github.com/huggingface/transformers/blob/v4.57.1/src/transformers/models/qwen2_vl/image_processing_qwen2_vl_fast.py','cases':results};(out/'preprocess_acceptance.json').write_text(json.dumps(report,indent=2)+'\n');sys.exit(1 if fail else 2)
