from pathlib import Path
import argparse,subprocess,json,numpy as np
from PIL import Image
p=Path('artifact/acceptance/phase6_continuation/preprocess');parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
if args.output.exists():raise SystemExit('refusing to overwrite')
rows=[]
for i,path in enumerate(['artifact/acceptance/qwen35_vision/red_card.jpg','artifact/acceptance/phase5_6_1/ocr_cases/digits_png.png','artifact/acceptance/phase5_6_1/ocr_cases/zh_jpg.jpg']):
 raw=p/f'decode_{i}.bin'; r=subprocess.run([str(p/'decode_probe'),path,str(raw)],capture_output=True,text=True,check=True);w,h=map(int,r.stdout.split()); native=np.fromfile(raw,dtype=np.float32).reshape(h,w,3);raw.unlink(); ref=np.asarray(Image.open(path).convert('RGB'),dtype=np.float32);d=native-ref;nz=np.flatnonzero(d);rows.append({'image':path,'shape':[h,w,3],'mismatched_channels':int(nz.size),'max_abs':float(abs(d).max()),'first_divergent':list(map(int,np.unravel_index(nz[0],d.shape))) if nz.size else None})
args.output.write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows,indent=2))
