from pathlib import Path
import numpy as np,csv
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';rows=[]
for stage in ['norm1','qkv','rope_output','av_output','projection','norm2','fc1','fc2']:
 a=np.load(q/'official_attention_float_default'/f'{stage}.npy').astype('float64');b=np.fromfile(q/'native_attention_float_default'/f'{stage}.f32',dtype='<f4').reshape(a.shape).astype('float64');d=b-a;i=np.unravel_index(np.argmax(abs(d)),a.shape)
 rows.append(dict(layer=0,operator=stage,scope='official input; subsequent native and official intermediates diverge',max_abs=float(abs(d).max()),mean_abs=float(abs(d).mean()),relative_l2=float(np.linalg.norm(d)/np.linalg.norm(a)),cosine=float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),rmse=float(np.sqrt(np.mean(d*d))),worst_token=i[-2],worst_channel=i[-1],official_nonfinite=int((~np.isfinite(a)).sum()),native_nonfinite=int((~np.isfinite(b)).sum())))
with (p/'vision_operator_error_matrix.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
