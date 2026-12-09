#!/usr/bin/env python3
import pathlib,sys,subprocess,json,importlib.util,numpy as np
from PIL import Image
p=pathlib.Path('/tmp/neurx_native_multimodal_phase4'); repo=pathlib.Path('/app/shuwen/neurx');model='/app/shuwen/model/Qwen3.6-35B-A3B';spec=importlib.util.spec_from_file_location('ref',repo/'src/runtime/model/qwen35_image_preprocess.py');ref=importlib.util.module_from_spec(spec);spec.loader.exec_module(ref)
a=np.zeros((259,351,3),np.uint8);a[:,:,0]=np.arange(351,dtype=np.uint16)%256;a[:,:,1]=np.arange(259,dtype=np.uint16)[:,None]%256;a[:,:,2]=((np.indices((259,351)).sum(0)%2)*255).astype(np.uint8);Image.fromarray(a).save(p/'pattern.png');Image.fromarray(a).convert('L').save(p/'gray.png');Image.fromarray(a).convert('RGBA').save(p/'alpha.png');Image.fromarray(a).save(p/'pattern.jpg',quality=90)
for name,color in [('red',(255,0,0)),('green',(0,255,0)),('blue',(0,0,255))]:
 Image.new('RGB',(256,256),color).save(p/(name+'.png'))
files=[p/(c+'.png') for c in ['red','green','blue']]+[p/x for x in ['pattern.png','gray.png','alpha.png','pattern.jpg']]+[repo/'artifact/acceptance/qwen35_vision/text_card.jpg']
results=[]
for img in files:
 raw=p/'probe.f32';r=subprocess.run([str(p/'native_image_probe'),model,str(img),str(raw),'65536'],capture_output=True,text=True);row={'file':str(img),'exit':r.returncode,'stdout':r.stdout.strip(),'stderr':r.stderr.strip()}
 if r.returncode==0:
  with Image.open(img) as im: expected,grid=ref.preprocess_image(im,max_pixels=65536)
  got=np.fromfile(raw,dtype=np.float32).reshape(expected.shape);diff=np.abs(got.astype(np.float64)-expected.astype(np.float64)); row.update(shape=expected.shape,grid=grid,max_abs=float(diff.max()),rmse=float(np.sqrt(np.mean(diff**2))),relative_l2=float(np.linalg.norm(diff.ravel())/(np.linalg.norm(expected.ravel()) or 1)),nonfinite=int(np.size(got)-np.isfinite(got).sum()))
 results.append(row)
print(json.dumps(results,indent=2));(p/'preprocess_comparison.json').write_text(json.dumps(results,indent=2)+'\n')
sys.exit(1 if any(r['exit'] or r.get('nonfinite',1) for r in results) or any(r['max_abs'] != 0 for r in results[:3]) else 2)
