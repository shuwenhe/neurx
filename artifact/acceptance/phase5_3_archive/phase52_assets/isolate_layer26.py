import json,torch,numpy as np
from pathlib import Path
from safetensors import safe_open
from transformers import AutoConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeVisionModel, get_vision_position_ids, get_vision_attention_seqlens
p=Path('/app/shuwen/model/Qwen3.6-35B-A3B'); out=Path('/tmp/neurx_phase52_assets');torch.set_num_threads(2);torch.set_default_dtype(torch.bfloat16)
c=AutoConfig.from_pretrained(p,local_files_only=True);m=Qwen3_5MoeVisionModel(c.vision_config).eval(); state=m.state_dict();idx=json.loads((p/'model.safetensors.index.json').read_text())['weight_map']; pref='model.visual.blocks.26.'
with torch.no_grad():
 for shard in sorted({v for k,v in idx.items() if k.startswith(pref)}):
  with safe_open(p/shard,framework='pt',device='cpu') as f:
   for k,v in idx.items():
    if k.startswith(pref) and v==shard:state[k[len('model.visual.'):]].copy_(f.get_tensor(k))
 grid=torch.tensor([[1,10,22]]); pos=get_vision_position_ids(grid,m.spatial_merge_size,kwargs={});cu,maxlen=get_vision_attention_seqlens(grid,m.config,kwargs={});r=m.rotary_pos_emb(pos).reshape(220,-1); emb=torch.cat((r,r),dim=-1); x=torch.from_numpy(np.fromfile(out/'native_trace/layer_25.f32',dtype=np.float32).reshape(220,1152)).to(torch.bfloat16); y=m.blocks[26](x,cu_seqlens=cu,max_seqlen=maxlen,position_embeddings=(emb.cos(),emb.sin())).float().numpy();np.save(out/'official_layer26_same_input.npy',y)
 native=np.fromfile(out/'native_trace/layer_26.f32',dtype=np.float32).reshape(y.shape); diff=np.abs(native.astype('f8')-y.astype('f8'));i=np.unravel_index(diff.argmax(),diff.shape);print('same_input stage26 max',diff.max(),'mean',diff.mean(),'relative_l2',np.linalg.norm(diff)/np.linalg.norm(y.astype('f8')),'worst',i,'official',y[i],'native',native[i],'nonfinite',(~np.isfinite(y)).sum())
