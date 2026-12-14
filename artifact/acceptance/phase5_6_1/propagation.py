from pathlib import Path
import numpy as np,csv
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';rows=[]
for i in range(27):
 oi=np.fromfile(p/'official_layer_inputs'/f'input_{i:02d}.f32',dtype='<f4').astype('float64');ni=np.fromfile(q/'postfix_low'/('vision_after_position.f32' if i==0 else f'vision_layer_{i-1}.f32'),dtype='<f4').astype('float64');c=np.load(q/'official_vision_float_default'/f'layer_{i:02d}.npy').ravel().astype('float64');d=np.load(p/'official_cross_layers'/f'output_{i:02d}.npy').ravel().astype('float64');b=np.fromfile(p/'native_cross_layers_out'/f'output_{i:02d}.f32',dtype='<f4').astype('float64');a=np.fromfile(q/'postfix_low'/f'vision_layer_{i}.f32',dtype='<f4').astype('float64');ie=np.linalg.norm(ni-oi);oo=np.linalg.norm(d-c);no=np.linalg.norm(a-b)
 rows.append(dict(layer=i,input_abs_l2=float(ie),official_output_input_effect_abs_l2=float(oo),native_output_input_effect_abs_l2=float(no),official_abs_error_gain=float(oo/ie) if ie else None,native_abs_error_gain=float(no/ie) if ie else None,input_relative_l2=float(ie/np.linalg.norm(oi)),official_output_input_effect_relative_l2=float(oo/np.linalg.norm(c)),local_implementation_relative_l2=float(np.linalg.norm(b-c)/np.linalg.norm(c)),total_relative_l2=float(np.linalg.norm(a-c)/np.linalg.norm(c))))
with (p/'vision_error_propagation.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('max official input-error absolute gain',max(rows,key=lambda a:a['official_abs_error_gain'] or 0))
