from pathlib import Path
import argparse, subprocess, json
import numpy as np
from PIL import Image
parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,required=True); args=parser.parse_args()
if args.output.exists(): raise SystemExit(f'refusing to overwrite {args.output}')
p=Path('artifact/acceptance/phase6_continuation/preprocess'); paths=['artifact/acceptance/qwen35_vision/red_card.jpg','artifact/acceptance/phase5_6_1/ocr_cases/digits_png.png','artifact/acceptance/phase5_6_1/ocr_cases/zh_jpg.jpg']; rows=[]
for i,im in enumerate(paths):
 raw=p/f'resize_{i}.bin'; r=subprocess.run([str(p/'resize_probe'),'/app/shuwen/model/Qwen3.6-35B-A3B',im,str(raw)],capture_output=True,text=True,check=True); ow,oh,w,h=map(int,r.stdout.split()); native=np.fromfile(raw,dtype=np.float32).reshape(h,w,3); raw.unlink(); reference=np.asarray(Image.open(im).convert('RGB').resize((w,h),Image.Resampling.BICUBIC),dtype=np.float32); d=native-reference; nonzero=np.flatnonzero(d); row={'image':im,'original_wh':[ow,oh],'resize_wh':[w,h],'differing_channels':int(nonzero.size),'max_abs_rgb_8bit':float(abs(d).max()),'first_divergent':list(map(int,np.unravel_index(nonzero[0],d.shape))) if nonzero.size else None}; rows.append(row)
args.output.write_text(json.dumps(rows,indent=2)+'\n'); print(json.dumps(rows,indent=2))
