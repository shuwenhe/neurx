from pathlib import Path
import json,time
import numpy as np,torch
from transformers import Qwen3_5MoeForConditionalGeneration
from transformers.modeling_outputs import BaseModelOutputWithPooling
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';out=p/'official_router_cross';out.mkdir(exist_ok=False);torch.set_num_threads(2)
model=Qwen3_5MoeForConditionalGeneration.from_pretrained('/app/shuwen/model/Qwen3.6-35B-A3B',local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(out/'offload'),low_cpu_mem_usage=True).eval();current=['official']
modules=[(name,m) for name,m in model.named_modules() if m.__class__.__name__=='Qwen3_5MoeTopKRouter']
print('routers',len(modules),flush=True)
if len(modules)!=40:raise RuntimeError('unexpected router count')
for i,(name,module) in enumerate(modules):
 def hook(module,args,result,i=i):
  scores,weights,ids=result
  np.savez(out/f'{current[0]}_layer_{i:02d}.npz',probabilities=scores.detach().float().cpu().numpy(),weights=weights.detach().float().cpu().numpy(),ids=ids.detach().cpu().numpy())
 module.register_forward_hook(hook)
ids=torch.tensor(np.fromfile(q/'capture/input_ids.i32',dtype='<i4').astype(np.int64)).unsqueeze(0);pixels=torch.from_numpy(np.fromfile(q/'capture/pixel_values.f32',dtype='<f4').reshape(220,1536).copy()).bfloat16();grid=torch.tensor([[1,10,22]]);mask=(ids==248056).long()
visuals={'official':np.load(q/'official_vision_float_default/merger.npy'),'native':np.fromfile(q/'final_capture/vision_merger.f32',dtype='<f4').reshape(55,2048)}
for kind,v in visuals.items():
 current[0]=kind;vis=torch.from_numpy(v.copy()).bfloat16();model.model.get_image_features=lambda *args,**kwargs:BaseModelOutputWithPooling(pooler_output=(vis,))
 t=time.monotonic()
 with torch.inference_mode():y=model(input_ids=ids,pixel_values=pixels,image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=mask,use_cache=False)
 y.logits[0,-1].float().cpu().numpy().astype('<f4').tofile(out/f'{kind}_logits.f32');print(kind,'elapsed',time.monotonic()-t,flush=True)
