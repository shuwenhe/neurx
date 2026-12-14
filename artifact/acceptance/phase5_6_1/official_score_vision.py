"""Real checkpoint reference, CPU BF16 with accelerate disk offload; no fake weights."""
import json,time,hashlib
from pathlib import Path
import numpy as np, torch, transformers, accelerate
from transformers import Qwen3_5MoeForConditionalGeneration
p=Path(__file__).resolve().parent.parent/'phase5_6'; model_dir='/app/shuwen/model/Qwen3.6-35B-A3B'; out=p.parent/'phase5_6_1'/'official_score_vision'; out.mkdir(exist_ok=True)
torch.set_num_threads(2)
print('versions',torch.__version__,transformers.__version__,accelerate.__version__,flush=True)
t0=time.monotonic()
model=Qwen3_5MoeForConditionalGeneration.from_pretrained(model_dir,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(out/'offload'),low_cpu_mem_usage=True).eval()
print('load_seconds',time.monotonic()-t0,'device_map',model.hf_device_map,flush=True)
from transformers.modeling_outputs import BaseModelOutputWithPooling
native_visual=torch.from_numpy(np.fromfile(p.parent/'phase5_6_1'/'precision_score/merger.f32',dtype='<f4').reshape(55,2048).copy()).to(torch.bfloat16)
def inject_visual(*args,**kwargs):
    return BaseModelOutputWithPooling(pooler_output=(native_visual,))
model.model.get_image_features=inject_visual
print('injected native visual embedding',flush=True)
ids=torch.tensor(np.fromfile(p/'capture/input_ids.i32',dtype='<i4').astype(np.int64)).unsqueeze(0)
pixels=torch.from_numpy(np.fromfile(p/'capture/pixel_values.f32',dtype='<f4').reshape(220,1536).copy()).to(torch.bfloat16)
grid=torch.tensor([[1,10,22]]); mask=(ids==248056).long()
with torch.inference_mode():
    y=model(input_ids=ids,pixel_values=pixels,image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=mask,use_cache=False)
logits=y.logits[0,-1].float().cpu().numpy(); logits.astype('<f4').tofile(out/'first_token_logits.f32')
print('elapsed',time.monotonic()-t0,'shape',logits.shape,'nonfinite',int((~np.isfinite(logits)).sum()),'argmax',int(logits.argmax()),flush=True)
