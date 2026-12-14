import json,time
from pathlib import Path
import numpy as np,torch
from transformers import Qwen3_5MoeForConditionalGeneration,AutoTokenizer
p=Path(__file__).resolve().parent;d='/app/shuwen/model/Qwen3.6-35B-A3B';torch.set_num_threads(2);t=time.monotonic();tok=AutoTokenizer.from_pretrained(d,local_files_only=True);prompt='What is 2+2? Answer only with one digit.'
ids=tok.apply_chat_template([{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_tensors='pt')['input_ids'];model=Qwen3_5MoeForConditionalGeneration.from_pretrained(d,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(p/'official_text_retry/offload'),low_cpu_mem_usage=True).eval();eos=set(json.loads((Path(d)/'generation_config.json').read_text())['eos_token_id']);new=[];ended=False
with torch.inference_mode():
 for step in range(4):
  y=model(input_ids=ids,attention_mask=torch.ones_like(ids),use_cache=False);n=int(y.logits[0,-1].argmax());print('step',step,'id',n,'seconds',time.monotonic()-t,flush=True)
  if n in eos:ended=True;break
  new.append(n);ids=torch.cat((ids,torch.tensor([[n]])),dim=1)
r={'prompt':prompt,'ids':new,'answer':tok.decode(new,skip_special_tokens=True),'eos':ended,'budget':4,'seconds':time.monotonic()-t};(p/'official_text_retry/result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r),flush=True)
