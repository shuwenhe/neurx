import json,torch,numpy as np
from pathlib import Path
from safetensors import safe_open
from transformers import AutoConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeVisionModel,get_vision_position_ids,get_vision_attention_seqlens
p=Path('/app/shuwen/model/Qwen3.6-35B-A3B'); out=Path('/tmp/neurx_phase53');torch.set_num_threads(2);torch.set_default_dtype(torch.bfloat16)
c=AutoConfig.from_pretrained(p,local_files_only=True);m=Qwen3_5MoeVisionModel(c.vision_config).eval();state=m.state_dict();idx=json.loads((p/'model.safetensors.index.json').read_text())['weight_map']; pref='model.visual.blocks.26.'
def save(name,t):
 if isinstance(t,tuple):t=t[0]
 np.save(out/('official_'+name+'.npy'),t.detach().float().cpu().numpy())
def hook(name):return lambda mod,args,result:save(name,result)
def pre(name):return lambda mod,args:save(name,args[0])
with torch.no_grad():
 for shard in sorted({v for k,v in idx.items() if k.startswith(pref)}):
  with safe_open(p/shard,framework='pt',device='cpu') as f:
   for k,v in idx.items():
    if k.startswith(pref) and v==shard:state[k[len('model.visual.'):]].copy_(f.get_tensor(k))
 b=m.blocks[26];b.norm1.register_forward_hook(hook('norm1_output'));b.attn.qkv.register_forward_hook(hook('qkv_output'));b.attn.proj.register_forward_pre_hook(pre('attention_av_output'));b.attn.proj.register_forward_hook(hook('projection_output'));b.norm2.register_forward_pre_hook(pre('residual1'));b.norm2.register_forward_hook(hook('norm2_output'));b.mlp.linear_fc1.register_forward_hook(hook('fc1_output'));b.mlp.linear_fc2.register_forward_pre_hook(pre('fc2_input'));b.mlp.linear_fc2.register_forward_hook(hook('fc2_output'))
 grid=torch.tensor([[1,10,22]]);pos=get_vision_position_ids(grid,m.spatial_merge_size,kwargs={});cu,maxlen=get_vision_attention_seqlens(grid,m.config,kwargs={});r=m.rotary_pos_emb(pos).reshape(220,-1);emb=torch.cat((r,r),dim=-1);x=torch.from_numpy(np.fromfile('/app/shuwen/neurx/artifact/acceptance/phase5_3_archive/phase52_assets/native_trace/layer_25.f32',dtype=np.float32).reshape(220,1152)).to(torch.bfloat16);save('input',x);y=b(x,cu_seqlens=cu,max_seqlen=maxlen,position_embeddings=(emb.cos(),emb.sin()));save('final',y);print('official layer26 ops exported',flush=True)
