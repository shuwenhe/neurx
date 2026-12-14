from pathlib import Path
import numpy as np,csv
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';rows=[]
for stage in [f'layer_{i:02d}' for i in range(27)]+['merger']:
 a=np.load(q/'official_vision_float_default'/f'{stage}.npy').astype('float64');item={'stage':stage}
 for name,path in [('production',q/'postfix_low'/('vision_merger.f32' if stage=='merger' else f'vision_layer_{int(stage[-2:])}.f32')),('score_fp32',p/'precision_score'/('merger.f32' if stage=='merger' else f'layer_{int(stage[-2:])}.f32')),('probability_fp32',p/'precision_probability'/('merger.f32' if stage=='merger' else f'layer_{int(stage[-2:])}.f32'))]:
  b=np.fromfile(path,dtype='<f4').reshape(a.shape).astype('float64');d=b-a;item[name+'_relative_l2']=float(np.linalg.norm(d)/np.linalg.norm(a));item[name+'_max_abs']=float(abs(d).max());item[name+'_rmse']=float(np.sqrt(np.mean(d*d)))
 rows.append(item)
with (p/'vision_precision_single_changes.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for i in (0,13,26,27):print(rows[i])
