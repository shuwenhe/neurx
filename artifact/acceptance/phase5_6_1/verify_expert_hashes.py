from pathlib import Path
import json,hashlib,csv
import torch
from safetensors import safe_open
p=Path(__file__).resolve().parent;root=Path('/app/shuwen/model/Qwen3.6-35B-A3B');index=json.loads((root/'model.safetensors.index.json').read_text())['weight_map'];native={}
for line in (p/'expert_hash_native.csv').read_text().splitlines():
 i,k,n,h=line.split(',');native[(int(i),k)]=(int(n),h)
rows=[]
for kind,key in [('gate_up','model.language_model.layers.0.mlp.experts.gate_up_proj'),('down','model.language_model.layers.0.mlp.experts.down_proj')]:
 with safe_open(root/index[key],framework='pt',device='cpu') as f:
  a=f.get_slice(key)
  for i in [1,3,8,25,36,149,167,190,245]:
   t=a[i];assert t.dtype==torch.bfloat16
   raw=t.contiguous().view(torch.uint16).numpy().tobytes();h=hashlib.sha256(raw).hexdigest();n,nh=native[(i,kind)];rows.append(dict(layer=0,expert=i,tensor=kind,bytes=len(raw),official_sha256=h,native_sha256=nh,equal=len(raw)==n and h==nh))
with (p/'expert_hash_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('matched',sum(r['equal'] for r in rows),'/',len(rows));assert all(r['equal'] for r in rows)
