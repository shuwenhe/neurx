import csv,json,hashlib
from pathlib import Path
import numpy as np,torch
from safetensors import safe_open
p=Path(__file__).resolve().parent;root=Path('/app/shuwen/model/Qwen3.6-35B-A3B');d=p/'moe_probe_routes';idx=json.loads((root/'model.safetensors.index.json').read_text())['weight_map'];torch.set_num_threads(2);rows=[];first=None
for i in range(40):
 key=f'model.language_model.layers.{i}.mlp.gate.weight'
 with safe_open(root/idx[key],framework='pt',device='cpu') as f:w=f.get_tensor(key)
 x=np.concatenate([np.fromfile(d/f'call_{j}_input.f32',dtype='<f4').reshape(-1,2048) for j in (i,40+i)]);native_logits=np.concatenate([np.fromfile(d/f'call_{j}_logits.f32',dtype='<f4').reshape(-1,256) for j in (i,40+i)]);native_ids=np.concatenate([np.fromfile(d/f'call_{j}_indices.i32',dtype='<i4').reshape(-1,8) for j in (i,40+i)])
 with torch.inference_mode():
  y=torch.nn.functional.linear(torch.from_numpy(x).bfloat16(),w).float();prob=y.softmax(dim=-1);val,ids=prob.topk(8,dim=-1)
 a=y.numpy();b=native_logits;oid=ids.numpy();same=np.array([set(u)==set(v) for u,v in zip(oid,native_ids)]);bad=np.flatnonzero(~same);dif=b.astype('float64')-a.astype('float64');den=np.linalg.norm(a.astype('float64'))
 if first is None and len(bad):
  j=int(bad[0]);v=torch.topk(prob[j],9).values;first={'layer':i,'token':j,'official_ids':oid[j].tolist(),'native_ids':native_ids[j].tolist(),'official_8_9_probability_gap':float(v[7]-v[8]),'official_logits':a[j,oid[j]].tolist(),'native_logits':b[j,oid[j]].tolist()}
 rows.append(dict(layer=i,tokens=len(x),input='native captured BF16 router input',expert_sets_differ=int((~same).sum()),first_disagreement_token=int(bad[0]) if len(bad) else '',logits_max_abs=float(abs(dif).max()),logits_mean_abs=float(abs(dif).mean()),logits_relative_l2=float(np.linalg.norm(dif)/den),logits_exact_values=int((a==b).sum()),logits_total_values=a.size,weight_sha256=hashlib.sha256(w.view(torch.uint16).numpy().tobytes()).hexdigest()))
with (p/'router_same_input_comparison.csv').open('w',newline='') as f:
 cw=csv.DictWriter(f,fieldnames=rows[0]);cw.writeheader();cw.writerows(rows)
res={'scope':'same native router input and identical checkpoint BF16 gate weight; official torch BF16 linear/softmax/topk versus native captured router logits/selection','first_set_disagreement':first,'disagreement_positions':sum(x['expert_sets_differ'] for x in rows),'total_positions':sum(x['tokens'] for x in rows),'max_logits_abs':max(x['logits_max_abs'] for x in rows)};(p/'router_same_input_summary.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res,indent=2))
