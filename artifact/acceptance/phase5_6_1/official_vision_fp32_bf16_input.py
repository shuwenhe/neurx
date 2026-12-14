import json, time
from pathlib import Path
import numpy as np
import torch
from safetensors import safe_open
from transformers import AutoConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeVisionModel
p=Path('/app/shuwen/model/Qwen3.6-35B-A3B'); out=Path('/app/shuwen/neurx/artifact/acceptance/phase5_6_1/official_vision_fp32_bf16_input'); out.mkdir(exist_ok=True)
torch.set_num_threads(2); torch.set_default_dtype(torch.float32)
c=AutoConfig.from_pretrained(p,local_files_only=True)
model=Qwen3_5MoeVisionModel(c.vision_config).eval()
torch.set_default_dtype(torch.float32) # Match from_pretrained full model global dtype after BF16 model construction.
state=model.state_dict(); idx=json.loads((p/'model.safetensors.index.json').read_text())['weight_map']; mapping={k[len('model.visual.'):]:v for k,v in idx.items() if k.startswith('model.visual.')}
print('expected',len(state),'checkpoint',len(mapping),'missing',list(set(state)-set(mapping)),'unexpected',list(set(mapping)-set(state)),flush=True)
if set(state)!=set(mapping): raise SystemExit(1)
with torch.no_grad():
 for shard in sorted(set(mapping.values())):
  with safe_open(p/shard,framework='pt',device='cpu') as f:
   for k,v in mapping.items():
    if v==shard: state[k].copy_(f.get_tensor('model.visual.'+k))
 print('weights_loaded',flush=True)
 def hook(name):
  def save(module, args, result):
   x=result[0] if isinstance(result,tuple) else result
   x=x.detach().float().cpu().numpy(); np.save(out/(name+'.npy'),x)
   print(name, x.shape, 'nonfinite',int((~np.isfinite(x)).sum()),flush=True)
  return save
 model.blocks[0].register_forward_pre_hook(lambda module,args: np.save(out/'layer_00_input.npy',args[0].detach().float().cpu().numpy()))
 model.patch_embed.register_forward_hook(hook('patch_embed'))
 for i,b in enumerate(model.blocks): b.register_forward_hook(hook('layer_%02d'%i))
 model.merger.register_forward_hook(hook('merger'))
 data=torch.from_numpy(np.fromfile('/app/shuwen/neurx/artifact/acceptance/phase5_6/capture/pixel_values.f32',dtype='<f4').reshape(220,1536)).to(torch.bfloat16).to(torch.float32)
 begin=time.monotonic(); y=model(data,torch.tensor([[1,10,22]])); print('output_type',type(y),'elapsed',time.monotonic()-begin,flush=True)
