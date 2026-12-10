import json,hashlib,numpy as np, torch
from pathlib import Path
from transformers import AutoTokenizer
from safetensors import safe_open
p=Path('/app/shuwen/model/Qwen3.6-35B-A3B'); a=Path('/app/shuwen/neurx/artifact/acceptance/phase5_4')
t=AutoTokenizer.from_pretrained(p,local_files_only=True)
toks=t.encode('<|im_start|>user\n',add_special_tokens=False)+t.encode('<|vision_start|>',add_special_tokens=False); offset=len(toks); toks += [t.convert_tokens_to_ids('<|image_pad|>')]*55; toks+=t.encode('<|vision_end|>',add_special_tokens=False)+t.encode('Read the text exactly as shown in the image.',add_special_tokens=False)+t.encode('<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n',add_special_tokens=False)
index=json.load(open(p/'model.safetensors.index.json'))['weight_map']; names=[x for x in index if x.endswith('embed_tokens.weight')]; assert len(names)==1,names
with safe_open(p/index[names[0]],framework='pt',device='cpu') as f:
    rows=f.get_slice(names[0]); arr=np.stack([rows[i:i+1].float().numpy()[0] for i in toks])
visual=np.fromfile(a/'production_visual.f32',dtype=np.float32).reshape(55,2048);arr[offset:offset+55]=visual
native=np.fromfile(a/'production_inputs.f32',dtype=np.float32).reshape(-1,2048); diff=native.astype(np.float64)-arr.astype(np.float64); norm=np.linalg.norm(arr.astype(np.float64)); logits=np.fromfile(a/'production_logits.f32',dtype=np.float32); ids=np.argsort(logits)[-5:][::-1]
res={'shape_official':list(arr.shape),'shape_captured':list(native.shape),'tokens':toks,'image_offset':offset,'visual_tokens':55,'max_abs':float(np.max(np.abs(diff))),'mean_abs':float(np.mean(np.abs(diff))),'relative_l2':float(np.linalg.norm(diff)/norm),'cosine':float(np.dot(arr.ravel().astype(np.float64),native.ravel().astype(np.float64))/(norm*np.linalg.norm(native.astype(np.float64)))),'nan':int(np.isnan(native).sum()),'inf':int(np.isinf(native).sum()),'native_logits_top5':[{'id':int(i),'text':t.decode([int(i)]),'logit':float(logits[i])} for i in ids]}
np.save(a/'official_input_same_visual.npy',arr);(a/'input_comparison.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps({k:v for k,v in res.items() if k!='tokens'},indent=2))
