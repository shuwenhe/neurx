"""Real checkpoint reference, CPU BF16 with accelerate disk offload; no fake weights."""
import json,time,hashlib
from pathlib import Path
import numpy as np, torch, transformers, accelerate
from transformers import Qwen3_5MoeForConditionalGeneration
p=Path(__file__).resolve().parent; model_dir='/app/shuwen/model/Qwen3.6-35B-A3B'; out=p/'official_generation'; out.mkdir(exist_ok=True)
torch.set_num_threads(2)
print('versions',torch.__version__,transformers.__version__,accelerate.__version__,flush=True)
t0=time.monotonic()
model=Qwen3_5MoeForConditionalGeneration.from_pretrained(model_dir,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(out/'offload'),low_cpu_mem_usage=True).eval()
print('load_seconds',time.monotonic()-t0,'device_map',model.hf_device_map,flush=True)
ids=torch.tensor(np.fromfile(p/'capture/input_ids.i32',dtype='<i4').astype(np.int64)).unsqueeze(0)
pixels=torch.from_numpy(np.fromfile(p/'capture/pixel_values.f32',dtype='<f4').reshape(220,1536).copy()).to(torch.bfloat16)
grid=torch.tensor([[1,10,22]]); mask=(ids==248056).long()
from transformers import AutoTokenizer
with torch.inference_mode():
    result=model.generate(input_ids=ids,pixel_values=pixels,image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=mask,max_new_tokens=4,do_sample=False,use_cache=True)
new=result[0,ids.shape[1]:].cpu().tolist()
tok=AutoTokenizer.from_pretrained(model_dir,local_files_only=True)
print('generated_ids',new,'text',repr(tok.decode(new,skip_special_tokens=True)),'elapsed',time.monotonic()-t0,flush=True)
(out/'result.json').write_text(json.dumps({'generated_ids':new,'text':tok.decode(new,skip_special_tokens=True),'budget':4,'elapsed_seconds':time.monotonic()-t0},ensure_ascii=False,indent=2)+'\n')
