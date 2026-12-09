#!/usr/bin/env python3
import hashlib,json,pathlib,struct,sys
root=pathlib.Path('/app/shuwen/model/Qwen3.6-35B-A3B');out=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else pathlib.Path('/tmp/neurx_native_multimodal_phase2/merger_raw');out.mkdir(parents=True,exist_ok=True);idx=json.loads((root/'model.safetensors.index.json').read_text())['weight_map'];names={'norm.weight':[1152],'norm.bias':[1152],'linear_fc1.weight':[4608,4608],'linear_fc1.bias':[4608],'linear_fc2.weight':[2048,4608],'linear_fc2.bias':[2048]};all=[]
for n,shape in names.items():
 key='model.visual.merger.'+n;shard=idx[key]
 with (root/shard).open('rb') as f:
  h=struct.unpack('<Q',f.read(8))[0];meta=json.loads(f.read(h))[key];a,b=meta['data_offsets'];f.seek(8+h+a);data=f.read(b-a)
 if meta['dtype']!='BF16' or meta['shape']!=shape or len(data)!=b-a:raise ValueError(key)
 (out/(n+'.bin')).write_bytes(data);all.append({'name':key,'shape':shape,'dtype':'BF16','shard':shard,'offset':8+h+a,'length':len(data),'sha256':hashlib.sha256(data).hexdigest()})
(out/'manifest.json').write_text(json.dumps(all,indent=2)+'\n');print('extracted',len(all))
