from pathlib import Path
import numpy as np,json
p=Path('/app/shuwen/neurx/artifact/acceptance/phase5_4')
def comp(a,b):
 x=np.fromfile(p/a,dtype='f4').astype('f8');y=np.fromfile(p/b,dtype='f4').astype('f8');d=x-y
 return {'shape':[len(x)],'max_abs':float(abs(d).max()),'mean_abs':float(abs(d).mean()),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(x)),'top5_a':np.argsort(x)[-5:][::-1].tolist(),'top5_b':np.argsort(y)[-5:][::-1].tolist()}
r={'logits':comp('production_logits.f32','cache8_logits.f32'),'inputs':comp('production_inputs.f32','cache8_inputs.f32'),'visual':comp('production_visual.f32','cache8_visual.f32'),'stdout_equal':(p/'production_capture.stdout').read_bytes()==(p/'cache8_capture.stdout').read_bytes(),'limitations':'Expert selections, per-expert hashes and layer execution counts were not captured; full equivalence is not established.'};(p/'cache8_comparison.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
