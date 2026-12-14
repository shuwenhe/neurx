from pathlib import Path
import json,numpy as np,torch
from safetensors import safe_open
p=Path(__file__).resolve().parent; model=Path('/app/shuwen/model/Qwen3.6-35B-A3B'); ids=np.fromfile(p/'final_capture/input_ids.i32',dtype='<i4'); mask=np.fromfile(p/'final_capture/image_token_mask.i32',dtype='<i4').astype(bool)
key='model.language_model.embed_tokens.weight';shard=json.loads((model/'model.safetensors.index.json').read_text())['weight_map'][key]
with safe_open(model/shard,framework='pt',device='cpu') as f:
 s=f.get_slice(key);text=np.stack([s[int(i):int(i)+1].float().numpy()[0] for i in ids])
native=np.concatenate([np.fromfile(p/'final_capture'/f'inputs_embeds_chunk_{i}.f32',dtype='<f4').reshape(-1,2048) for i in (0,64)]);r={}
for name,file in [('native_visual','final_capture/vision_merger.f32'),('official_visual','official_vision_float_default/merger.f32')]:
 visual=np.fromfile(p/file,dtype='<f4').reshape(-1,2048);x=text.copy();x[mask]=visual;diff=x.astype('float64')-native.astype('float64');r[name]={'shape':list(x.shape),'exact':bool(np.array_equal(x,native)),'mismatch_count':int(np.count_nonzero(x!=native)),'max_abs':float(abs(diff).max()),'mean_abs':float(abs(diff).mean()),'rmse':float(np.sqrt(np.mean(diff*diff))),'relative_l2':float(np.linalg.norm(diff)/np.linalg.norm(x.astype('float64'))),'official_nonfinite':int((~np.isfinite(x)).sum()),'native_nonfinite':int((~np.isfinite(native)).sum())}
(p/'final_inputs_embeddings_comparison.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
