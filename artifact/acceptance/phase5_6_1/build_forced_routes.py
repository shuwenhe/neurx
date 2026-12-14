import json
from pathlib import Path
import numpy as np,torch
from safetensors import safe_open
p=Path(__file__).resolve().parent;root=Path('/app/shuwen/model/Qwen3.6-35B-A3B');d=p/'moe_probe_routes';out=p/'forced_router_ids';out.mkdir(exist_ok=False);idx=json.loads((root/'model.safetensors.index.json').read_text())['weight_map'];torch.set_num_threads(2)
for i in range(40):
 key=f'model.language_model.layers.{i}.mlp.gate.weight'
 with safe_open(root/idx[key],framework='pt',device='cpu') as f:w=f.get_tensor(key)
 for call in (i,40+i):
  x=np.fromfile(d/f'call_{call}_input.f32',dtype='<f4').reshape(-1,2048)
  with torch.inference_mode(): ids=torch.nn.functional.linear(torch.from_numpy(x).bfloat16(),w).float().softmax(-1).topk(8,dim=-1).indices.numpy().astype('<i4')
  ids.tofile(out/f'call_{call}_indices.i32')
print('wrote 80 call routing tensors; 2 chunks, 40 layers')
