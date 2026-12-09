#!/usr/bin/env python3
"""Independently extract layer-0 safetensors payloads for binding audit."""
import hashlib,json,pathlib,struct,sys
root=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);layer=int(sys.argv[3]) if len(sys.argv)>3 else 0;out.mkdir(parents=True,exist_ok=True)
names=['norm1.weight','norm1.bias','attn.qkv.weight','attn.qkv.bias','attn.proj.weight','attn.proj.bias','norm2.weight','norm2.bias','mlp.linear_fc1.weight','mlp.linear_fc1.bias','mlp.linear_fc2.weight','mlp.linear_fc2.bias']
shapes={'norm1.weight':[1152],'norm1.bias':[1152],'attn.qkv.weight':[3456,1152],'attn.qkv.bias':[3456],'attn.proj.weight':[1152,1152],'attn.proj.bias':[1152],'norm2.weight':[1152],'norm2.bias':[1152],'mlp.linear_fc1.weight':[4304,1152],'mlp.linear_fc1.bias':[4304],'mlp.linear_fc2.weight':[1152,4304],'mlp.linear_fc2.bias':[1152]}
index=json.loads((root/'model.safetensors.index.json').read_text())['weight_map'];report=[]
for name in names:
 key=f'model.visual.blocks.{layer}.'+name; shard=index[key]
 with (root/shard).open('rb') as f:
  hlen=struct.unpack('<Q',f.read(8))[0]; header=json.loads(f.read(hlen));meta=header[key];a,b=meta['data_offsets'];f.seek(8+hlen+a);data=f.read(b-a)
 if meta['dtype']!='BF16' or meta['shape']!=shapes[name] or len(data)!=b-a: raise ValueError(key)
 (out/(name+'.bin')).write_bytes(data)
 report.append({'name':key,'shape':meta['shape'],'dtype':meta['dtype'],'shard':shard,'offset':8+hlen+a,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
(out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
