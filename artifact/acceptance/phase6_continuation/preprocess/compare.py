from pathlib import Path
import argparse, hashlib, json, subprocess
import numpy as np
from PIL import Image
from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor
root=Path.cwd(); out=root/'artifact/acceptance/phase6_continuation/preprocess'; model='/app/shuwen/model/Qwen3.6-35B-A3B'
parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,required=True); args=parser.parse_args()
if args.output.exists(): raise SystemExit(f'refusing to overwrite {args.output}')
for mode in ('rgb','rgba'):
    fixture=out/f'no_resize_{mode}.png'
    if not fixture.exists():
        im=Image.new('RGB',(256,256)); im.putdata([((x*7)%256,(y*11)%256,(x+y)%256) for y in range(256) for x in range(256)])
        (im.convert('RGBA') if mode=='rgba' else im).save(fixture)
proc=Qwen2VLImageProcessor.from_pretrained(model,local_files_only=True,size={'shortest_edge':65536,'longest_edge':65536})
files=[out/'no_resize_rgb.png',out/'no_resize_rgba.png',root/'artifact/acceptance/qwen35_vision/red_card.jpg',root/'artifact/acceptance/qwen35_vision/text_card.jpg']+sorted((root/'artifact/acceptance/phase5_6_1/ocr_cases').glob('*.png'))+sorted((root/'artifact/acceptance/phase5_6_1/ocr_cases').glob('*.jpg'))
rows=[]
for i,path in enumerate(files):
    row={'image':str(path.relative_to(root)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    try:
        im=Image.open(path); row.update(original_size=list(im.size),original_mode=im.mode)
        official=proc(images=im,return_tensors='np'); ref=np.asarray(official['pixel_values']); grid=np.asarray(official['image_grid_thw']).tolist()[0]
        raw=out/f'pixels_{i}.bin'; p=subprocess.run([str(out/'native_image_probe'),model,str(path),str(raw),'65536'],capture_output=True,text=True)
        row.update(native_exit=p.returncode,native_stdout=p.stdout.strip(),native_stderr=p.stderr.strip(),official_grid=grid,official_shape=list(ref.shape),official_dtype=str(ref.dtype))
        if p.returncode: row['status']='FAIL'; rows.append(row); continue
        w,h,gh,gw,pw=map(int,p.stdout.split()); nat=np.fromfile(raw,dtype='<f4'); raw.unlink(); row['native_shape']=[gh*gw,pw]; row['native_dtype']=str(nat.dtype); row['resize']=[w,h]; row['native_grid']=[1,gh,gw]; row['visual_tokens']=gh*gw//4
        if nat.size!=ref.size or row['native_grid']!=grid: row['status']='FAIL'; rows.append(row); continue
        n=nat.astype(np.float64).reshape(ref.shape); a=ref.astype(np.float64); d=n-a; ad=np.abs(d); nz=np.flatnonzero(ad); worst=int(np.argmax(ad)); norm=float(np.linalg.norm(a)); nn=float(np.linalg.norm(n)); idx=lambda j:list(map(int,np.unravel_index(j,a.shape)))
        row.update(max_abs=float(ad.flat[worst]),mean_abs=float(ad.mean()),rmse=float(np.sqrt(np.mean(d*d))),relative_l2=float(np.linalg.norm(d)/norm) if norm else None,cosine=float(np.sum(a*n)/(norm*nn)) if norm and nn else None,first_divergent=idx(int(nz[0])) if nz.size else None,worst_divergent=idx(worst) if nz.size else None,worst_native=float(n.flat[worst]),worst_official=float(a.flat[worst]),nonfinite=int((~np.isfinite(n)).sum()),status='EXACT' if not nz.size else 'DIFFERENT')
    except Exception as e: row.update(status='ERROR',error=repr(e))
    rows.append(row)
args.output.write_text(json.dumps({'reference':str(type(proc)),'size':{'shortest_edge':65536,'longest_edge':65536},'results':rows},indent=2)+'\n')
for row in rows: print(row['image'],row['status'],row.get('max_abs'),row.get('relative_l2'),row.get('error',''))
