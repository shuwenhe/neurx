"""Real checkpoint reference, CPU BF16 with accelerate disk offload; no fake weights."""
import json,time,hashlib
from pathlib import Path
import numpy as np, torch, transformers, accelerate
from transformers import Qwen3_5MoeForConditionalGeneration
p=Path(__file__).resolve().parent; model_dir='/app/shuwen/model/Qwen3.6-35B-A3B'; out=p/'official_full_trace'; out.mkdir(exist_ok=True)
torch.set_num_threads(2)
print('versions',torch.__version__,transformers.__version__,accelerate.__version__,flush=True)
t0=time.monotonic()
model=Qwen3_5MoeForConditionalGeneration.from_pretrained(model_dir,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(out/'offload'),low_cpu_mem_usage=True).eval()
print('load_seconds',time.monotonic()-t0,'device_map',model.hf_device_map,flush=True)
def layer_hook(i):
 def save(module,args,result):
  value=result[0] if isinstance(result,tuple) else result
  np.save(out/('language_layer_%02d.npy'%i),value.detach().float().cpu().numpy())
  print('layer_done',i,flush=True)
 return save
for i,layer in enumerate(model.model.language_model.layers): layer.register_forward_hook(layer_hook(i))

ids=torch.tensor(np.fromfile(p/'capture/input_ids.i32',dtype='<i4').astype(np.int64)).unsqueeze(0)
pixels=torch.from_numpy(np.fromfile(p/'capture/pixel_values.f32',dtype='<f4').reshape(220,1536).copy()).to(torch.bfloat16)
grid=torch.tensor([[1,10,22]]); mask=(ids==248056).long()
with torch.inference_mode():
    y=model(input_ids=ids,pixel_values=pixels,image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=mask,use_cache=False)
logits=y.logits[0,-1].float().cpu().numpy(); logits.astype('<f4').tofile(out/'first_token_logits.f32')
print('elapsed',time.monotonic()-t0,'shape',logits.shape,'nonfinite',int((~np.isfinite(logits)).sum()),'argmax',int(logits.argmax()),flush=True)
