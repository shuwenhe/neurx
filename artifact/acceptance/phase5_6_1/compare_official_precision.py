from pathlib import Path
import csv,numpy as np
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';rows=[]
for stage in [f'layer_{i:02d}' for i in range(27)]+['merger']:
 a=np.load(p/'official_vision_fp32_bf16_input'/f'{stage}.npy').astype('float64');b=np.load(q/'official_vision_float_default'/f'{stage}.npy').astype('float64');d=b-a;idx=np.unravel_index(abs(d).argmax(),a.shape);rows.append(dict(stage=stage,comparison='official BF16 vs official FP32, identical BF16-rounded pixels and BF16 checkpoint',max_abs=float(abs(d).max()),mean_abs=float(abs(d).mean()),relative_l2=float(np.linalg.norm(d)/np.linalg.norm(a)),cosine=float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),rmse=float(np.sqrt(np.mean(d*d))),worst_token=int(idx[-2]),worst_channel=int(idx[-1]),reference_nonfinite=int((~np.isfinite(a)).sum()),candidate_nonfinite=int((~np.isfinite(b)).sum())))
with (p/'official_bf16_fp32_vision.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for x in [rows[0],rows[13],rows[26],rows[-1]]:print(x)
