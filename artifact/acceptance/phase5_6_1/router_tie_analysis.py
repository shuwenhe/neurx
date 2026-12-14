from pathlib import Path
import numpy as np,torch,json
from safetensors import safe_open
p=Path(__file__).resolve().parent;d=p/'moe_probe_routes';root=Path('/app/shuwen/model/Qwen3.6-35B-A3B');idx=json.loads((root/'model.safetensors.index.json').read_text())['weight_map'];torch.set_num_threads(2);stats={'differing_sets':0,'official_boundary_exact_tie':0,'native_boundary_exact_tie':0,'both_exact_tie':0,'no_exact_tie':0,'identical_all_router_logits':0,'disagreement_and_identical_logits':0};examples=[]
for i in range(40):
 key=f'model.language_model.layers.{i}.mlp.gate.weight'
 with safe_open(root/idx[key],framework='pt',device='cpu') as f:w=f.get_tensor(key)
 x=np.concatenate([np.fromfile(d/f'call_{j}_input.f32',dtype='<f4').reshape(-1,2048) for j in (i,40+i)]);log=np.concatenate([np.fromfile(d/f'call_{j}_logits.f32',dtype='<f4').reshape(-1,256) for j in (i,40+i)]);ni=np.concatenate([np.fromfile(d/f'call_{j}_indices.i32',dtype='<i4').reshape(-1,8) for j in (i,40+i)])
 with torch.inference_mode():ol=torch.nn.functional.linear(torch.from_numpy(x).bfloat16(),w).float();op=ol.softmax(-1);oi=op.topk(8,dim=-1).indices.numpy()
 ol=ol.numpy();op=op.numpy();npb=np.concatenate([np.fromfile(d/f'call_{j}_probabilities.f32',dtype='<f4').reshape(-1,256) for j in (i,40+i)])
 for t in range(len(x)):
  identical=np.array_equal(log[t],ol[t]);stats['identical_all_router_logits']+=int(identical)
  if set(oi[t])==set(ni[t]):continue
  o=np.sort(op[t])[-9:];n=np.sort(npb[t])[-9:];ot=o[0]==o[1];nt=n[0]==n[1];stats['differing_sets']+=1;stats['official_boundary_exact_tie']+=int(ot);stats['native_boundary_exact_tie']+=int(nt);stats['both_exact_tie']+=int(ot and nt);stats['no_exact_tie']+=int(not ot and not nt);stats['disagreement_and_identical_logits']+=int(identical)
  if len(examples)<5:examples.append({'layer':i,'token':t,'official_boundary_tie':bool(ot),'native_boundary_tie':bool(nt),'identical_logits':identical})
stats['examples']=examples;stats['scope']='one image; official CPU backend topk vs native GPU router; same captured native input and BF16 weights';(p/'router_tie_analysis.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats,indent=2))
