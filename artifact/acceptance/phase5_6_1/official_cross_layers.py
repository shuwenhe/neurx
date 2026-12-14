import json,time
from pathlib import Path
import numpy as np,torch
from safetensors import safe_open
from transformers import AutoConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeVisionModel
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';out=p/'official_cross_layers';out.mkdir(exist_ok=False);modelpath=Path('/app/shuwen/model/Qwen3.6-35B-A3B');torch.set_num_threads(2);torch.set_default_dtype(torch.bfloat16);c=AutoConfig.from_pretrained(modelpath,local_files_only=True);model=Qwen3_5MoeVisionModel(c.vision_config).eval();torch.set_default_dtype(torch.float32)
state=model.state_dict();idx=json.loads((modelpath/'model.safetensors.index.json').read_text())['weight_map'];mapping={k[len('model.visual.'):]:v for k,v in idx.items() if k.startswith('model.visual.')}
if set(state)!=set(mapping):raise RuntimeError('vision checkpoint mismatch')
with torch.no_grad():
 for shard in sorted(set(mapping.values())):
  with safe_open(modelpath/shard,framework='pt',device='cpu') as f:
   for k,v in mapping.items():
    if v==shard:state[k].copy_(f.get_tensor('model.visual.'+k))
 for i,block in enumerate(model.blocks):
  def replace(module,args,i=i):
   f=q/'postfix_low'/('vision_after_position.f32' if i==0 else f'vision_layer_{i-1}.f32');x=np.fromfile(f,dtype='<f4').reshape(220,1152);return (torch.from_numpy(x.copy()).to(dtype=args[0].dtype),)+args[1:]
  def save(module,args,result,i=i):
   np.save(out/f'output_{i:02d}.npy',result.detach().float().numpy());print(i,flush=True)
  block.register_forward_pre_hook(replace);block.register_forward_hook(save)
 data=torch.from_numpy(np.fromfile(q/'capture/pixel_values.f32',dtype='<f4').reshape(220,1536)).bfloat16();model(data,torch.tensor([[1,10,22]]))
