from pathlib import Path
from PIL import Image
import json, math
import numpy as np

ROOT=Path.cwd(); dest=ROOT/'artifact/acceptance/phase6_1/resize/trace_first_difference_v2.json'
if dest.exists(): raise SystemExit('refusing to overwrite')
cases=[('artifact/acceptance/qwen35_vision/red_card.jpg',288,192,33,58,1),('artifact/acceptance/phase5_6_1/ocr_cases/digits_png.png',416,192,83,267,0),('artifact/acceptance/phase5_6_1/ocr_cases/zh_jpg.jpg',416,128,76,206,0)]
def weights(size,out,index,old=False):
 scale=size/out; fs=max(1.,scale); support=2*fs; center=(index+.5)*scale
 start=max(0,int(center-support+.5)); end=min(size,int(center+support+.5))
 def cubic(x):
  x=abs(x)
  return ((1.5*x-2.5)*x*x+1) if x<1 else (((x-5)*x+8)*x-4)*-.5 if x<2 else 0.
 ws=[cubic((x-center+.5)/fs if old else (x-center+.5)*(1/fs)) for x in range(start,end)]; total=sum(ws); ws=[x/total for x in ws]; fixed=[int(x*(1<<22)+(-.5 if x<0 else .5)) for x in ws]
 return start,ws,fixed

def clip(n):return max(0,min(255,n))
rows=[]
for file,w,h,y,x,c in cases:
 img=np.array(Image.open(ROOT/file).convert('RGB')); oh,ow,_=img.shape
 sx,wx,qx=weights(ow,w,x); sy,wy,qy=weights(oh,h,y); _,oldwx,_=weights(ow,w,x,True); _,oldwy,_=weights(oh,h,y,True); stages=[]
 for j in range(len(wy)):
  source=[int(z) for z in img[sy+j,sx:sx+len(wx),c]]; af=sum(v*k for v,k in zip(source,oldwx)); ai=(1<<21)+sum(v*k for v,k in zip(source,qx)); stages.append({'source_y':sy+j,'source_x_start':sx,'source_pixels':source,'float_accumulation':af,'float_rounded_clipped':clip(math.floor(af+.5)),'fixed_accumulation_with_rounding_bias':ai,'fixed_rounded_clipped':clip(ai>>22)})
 f=sum(s['float_rounded_clipped']*k for s,k in zip(stages,oldwy)); q=(1<<21)+sum(s['fixed_rounded_clipped']*k for s,k in zip(stages,qy)); actual=int(np.asarray(Image.fromarray(img).resize((w,h),Image.Resampling.BICUBIC))[y,x,c]);rows.append({'image':file,'output_index_yxc':[y,x,c],'horizontal_weights':wx,'old_horizontal_weights':oldwx,'horizontal_fixed_weights':qx,'vertical_source_y_start':sy,'vertical_weights':wy,'old_vertical_weights':oldwy,'vertical_fixed_weights':qy,'horizontal_stages':stages,'vertical_float_accumulation':f,'old_result':clip(math.floor(f+.5)),'vertical_fixed_accumulation_with_rounding_bias':q,'fixed_result':clip(q>>22),'pillow_result':actual,'max_abs_rgb_error_before':1})
dest.write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps([{'image':r['image'],'old':r['old_result'],'fixed':r['fixed_result'],'pillow':r['pillow_result']} for r in rows],indent=2))
