import json, time
from pathlib import Path
import numpy as np
import torch
from safetensors import safe_open
from transformers import AutoConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeVisionModel
p=Path('/app/shuwen/model/Qwen3.6-35B-A3B'); out=Path('/app/shuwen/neurx/artifact/acceptance/phase5_6_1/official_attention_fp32_same_input'); out.mkdir(exist_ok=True)
torch.set_num_threads(2); torch.set_default_dtype(torch.float32)
c=AutoConfig.from_pretrained(p,local_files_only=True)
model=Qwen3_5MoeVisionModel(c.vision_config).eval()
torch.set_default_dtype(torch.float32)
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
 from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import apply_rotary_pos_emb_vision
 def attn_input(module,args,kwargs):
  x=args[0]; n=x.shape[0]; q,k,v=module.qkv(x).reshape(n,3,module.num_heads,-1).permute(1,0,2,3).unbind(0)
  q,k=apply_rotary_pos_emb_vision(q,k,*kwargs['position_embeddings'])
  mixed=torch.cat([q.reshape(n,-1),k.reshape(n,-1),v.reshape(n,-1)],dim=-1)
  np.save(out/'rope_output.npy',mixed.detach().float().cpu().numpy())
 def projection_input(module,args):
  np.save(out/'av_output.npy',args[0].detach().float().cpu().numpy())
 model.blocks[0].attn.register_forward_pre_hook(attn_input,with_kwargs=True)
 model.blocks[0].attn.proj.register_forward_pre_hook(projection_input)
 model.blocks[0].norm1.register_forward_hook(hook('norm1'))
 model.blocks[0].attn.qkv.register_forward_hook(hook('qkv'))
 model.blocks[0].attn.proj.register_forward_hook(hook('projection'))
 model.blocks[0].norm2.register_forward_hook(hook('norm2'))
 model.blocks[0].mlp.linear_fc1.register_forward_hook(hook('fc1'))
 model.blocks[0].mlp.linear_fc2.register_forward_hook(hook('fc2'))
 model.patch_embed.register_forward_hook(hook('patch_embed'))
 for i,b in enumerate(model.blocks): b.register_forward_hook(hook('layer_%02d'%i))
 model.merger.register_forward_hook(hook('merger'))
 model.blocks[0].register_forward_pre_hook(lambda module,args: (torch.from_numpy(np.load('/app/shuwen/neurx/artifact/acceptance/phase5_6/official_vision_float_default/layer_00_input.npy')).float(),)+args[1:])
 data=torch.from_numpy(np.fromfile('/app/shuwen/neurx/artifact/acceptance/phase5_6/capture/pixel_values.f32',dtype='<f4').reshape(220,1536)).to(torch.float32)
 begin=time.monotonic(); y=model(data,torch.tensor([[1,10,22]])); print('output_type',type(y),'elapsed',time.monotonic()-begin,flush=True)
