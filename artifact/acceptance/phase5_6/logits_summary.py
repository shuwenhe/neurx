from pathlib import Path
import json
import numpy as np
from transformers import AutoTokenizer
root=Path(__file__).resolve().parent
v=np.fromfile(root/'capture/first_token_logits.f32',dtype='<f4').astype(np.float64)
tok=AutoTokenizer.from_pretrained('/app/shuwen/model/Qwen3.6-35B-A3B',local_files_only=True)
p=np.exp(v-np.max(v)); p/=p.sum()
order=np.argsort(-v)[:10]
out={'top10':[{'id':int(i),'token':tok.decode([int(i)]),'logit':float(v[i]),'probability':float(p[i])} for i in order], 'top1_top2_margin':float(v[order[0]]-v[order[1]]),'note':'softmax covers all 248320 logits; native greedy excludes unallocated tokenizer IDs'}
(root/'first_token_top10.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(out,ensure_ascii=False,indent=2))
