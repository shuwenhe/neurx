from pathlib import Path
import numpy as np,csv
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';rows=[]
def metric(a,b):
 d=b-a;ind=np.unravel_index(abs(d).argmax(),d.shape)
 return dict(max_abs=float(abs(d).max()),mean_abs=float(abs(d).mean()),relative_l2=float(np.linalg.norm(d)/np.linalg.norm(a)),cosine=float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),rmse=float(np.sqrt(np.mean(d*d))),worst_token=int(ind[0]),worst_channel=int(ind[1]),reference_nonfinite=int((~np.isfinite(a)).sum()),native_nonfinite=int((~np.isfinite(b)).sum()))
for i in range(27):
 c=np.load(q/'official_vision_float_default'/f'layer_{i:02d}.npy').reshape(220,1152).astype('float64');a=np.fromfile(q/'postfix_low'/f'vision_layer_{i}.f32',dtype='<f4').reshape(220,1152).astype('float64');b=np.fromfile(p/'native_cross_layers_out'/f'output_{i:02d}.f32',dtype='<f4').reshape(220,1152).astype('float64');d=np.load(p/'official_cross_layers'/f'output_{i:02d}.npy').reshape(220,1152).astype('float64')
 for label,x,y in [('A_vs_C_total',c,a),('B_vs_C_same_official_input_local_implementation',c,b),('A_vs_D_same_native_input_local_implementation',d,a),('D_vs_C_input_effect_official',c,d),('A_vs_B_input_effect_native',b,a)]:rows.append(dict(layer=i,comparison=label,**metric(x,y)))
with (p/'vision_layer_error_matrix.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('wrote',len(rows),'comparisons')
