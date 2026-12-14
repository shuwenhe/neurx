import csv
from pathlib import Path
import numpy as np
p=Path(__file__).resolve().parent; rows=[]
for i in range(40):
 f=p/'official_full_trace'/f'language_layer_{i:02d}.npy'
 if not f.exists(): continue
 chunks=[p/'final_capture'/f'language_layer_{i}_chunk_{offset}.f32' for offset in (0,64)]
 if not all(q.exists() for q in chunks): continue
 a=np.load(f).astype('float64').reshape(79,2048); b=np.concatenate([np.fromfile(q,dtype='<f4').reshape(-1,2048) for q in chunks]).astype('float64');d=b-a
 rows.append({'layer':i,'shape':str(list(a.shape)),'max_abs':float(np.abs(d).max()),'mean_abs':float(np.abs(d).mean()),'rmse':float(np.sqrt(np.mean(d*d))),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(a)),'cosine':float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),'official_nonfinite':int((~np.isfinite(a)).sum()),'native_nonfinite':int((~np.isfinite(b)).sum())})
if rows:
 with (p/'language_layer_comparison_final.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('compared',len(rows),'layers')
