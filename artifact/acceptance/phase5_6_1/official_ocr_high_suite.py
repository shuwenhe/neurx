import json,time,hashlib
from pathlib import Path
import torch
from PIL import Image
from transformers import Qwen3_5MoeForConditionalGeneration,AutoTokenizer
from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor
p=Path(__file__).resolve().parent;model_dir='/app/shuwen/model/Qwen3.6-35B-A3B';out=p/'ocr_official_262144';out.mkdir(exist_ok=False);torch.set_num_threads(2)
proc=Qwen2VLImageProcessor.from_pretrained(model_dir,local_files_only=True,size={'shortest_edge':65536,'longest_edge':262144});tok=AutoTokenizer.from_pretrained(model_dir,local_files_only=True)
model=Qwen3_5MoeForConditionalGeneration.from_pretrained(model_dir,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(out/'offload'),low_cpu_mem_usage=True).eval();rows=[]
for case in json.loads((p/'ocr_cases/manifest.json').read_text()):
 start=time.monotonic();prompt='Read the text exactly as shown in the image. Output only the text.';z=proc(images=Image.open(case['path']).convert('RGB'),return_tensors='pt');grid=z['image_grid_thw'];count=int(grid.prod())//4
 text=tok.apply_chat_template([{'role':'user','content':[{'type':'image'},{'type':'text','text':prompt}]}],tokenize=False,add_generation_prompt=True,enable_thinking=False);ids=tok.encode(text,add_special_tokens=False);at=ids.index(248056);ids[at:at+1]=[248056]*count;ids=torch.tensor([ids]);tokens=[];eos=False
 with torch.inference_mode():
  for step in range(8):
   y=model(input_ids=ids,pixel_values=z['pixel_values'].to(torch.bfloat16),image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=(ids==248056).long(),use_cache=False);token=int(y.logits[0,-1].argmax());tokens.append(token)
   if token in {tok.eos_token_id,248046}: eos=True;break
   ids=torch.cat([ids,torch.tensor([[token]])],dim=1)
 row={**case,'prompt':prompt,'grid':grid.tolist(),'token_ids':tokens,'raw_decoded':tok.decode(tokens,skip_special_tokens=False),'answer':tok.decode(tokens,skip_special_tokens=True),'eos':eos,'truncated':not eos,'seconds':time.monotonic()-start,'generation':'full-prefix recompute, no cache'};rows.append(row);(out/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
