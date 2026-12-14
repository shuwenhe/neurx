from pathlib import Path
import csv,numpy as np
p=Path(__file__).resolve().parent;rows=[]
for stage in ['norm1','qkv','rope_output','av_output','projection','norm2','fc1','fc2']:
 a=np.load(p/'official_attention_float_default'/f'{stage}.npy').astype('float64');b=np.fromfile(p/'native_attention_float_default'/f'{stage}.f32',dtype='<f4').reshape(a.shape).astype('float64');d=b-a
 rows.append({'stage':stage,'shape':str(list(a.shape)),'max_abs':float(abs(d).max()),'mean_abs':float(abs(d).mean()),'rmse':float(np.sqrt(np.mean(d*d))),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(a)),'cosine':float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),'official_nonfinite':int((~np.isfinite(a)).sum()),'native_nonfinite':int((~np.isfinite(b)).sum())})
with (p/'attention_float_default_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for x in rows:print(x)
