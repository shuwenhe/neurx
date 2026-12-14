from pathlib import Path
import numpy as np,csv
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';rows=[]
for stage in ['norm1','qkv','rope_output','av_output','projection','norm2','fc1','fc2']:
 a=np.load(p/'official_attention_fp32_same_input'/f'{stage}.npy').astype('float64');b=np.load(q/'official_attention_float_default'/f'{stage}.npy').astype('float64');c=np.fromfile(q/'native_attention_float_default'/f'{stage}.f32',dtype='<f4').reshape(a.shape).astype('float64')
 for name,x in [('official_bf16',b),('native_production',c)]:
  d=x-a;idx=np.unravel_index(abs(d).argmax(),a.shape);rows.append(dict(stage=stage,comparison=name+'_vs_official_fp32',max_abs=float(abs(d).max()),mean_abs=float(abs(d).mean()),relative_l2=float(np.linalg.norm(d)/np.linalg.norm(a)),cosine=float(a.ravel()@x.ravel()/(np.linalg.norm(a)*np.linalg.norm(x))),rmse=float(np.sqrt(np.mean(d*d))),worst_token=int(idx[-2]),worst_channel=int(idx[-1])))
with (p/'layer0_official_fp32_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('wrote',len(rows),'comparisons')
