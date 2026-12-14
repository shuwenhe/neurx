import json,time
from pathlib import Path
import numpy as np,torch
from PIL import Image
from transformers import Qwen3_5MoeForConditionalGeneration,AutoTokenizer
from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor
p=Path(__file__).resolve().parent; model_dir='/app/shuwen/model/Qwen3.6-35B-A3B'; torch.set_num_threads(2)
proc=Qwen2VLImageProcessor.from_pretrained(model_dir,local_files_only=True,size={'shortest_edge':65536,'longest_edge':65536}); tok=AutoTokenizer.from_pretrained(model_dir,local_files_only=True)
model=Qwen3_5MoeForConditionalGeneration.from_pretrained(model_dir,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(p/'qa/official_offload'),low_cpu_mem_usage=True).eval()
prompt='What is the dominant color in this image? Answer with one word.'; rows=[]
for color in ['hello','numbers','chinese']:
 prompt={'hello':'Read the text exactly as shown in the image.','numbers':'Read the digits exactly as shown in the image.','chinese':'请准确识别图片中的文字，只输出文字。'}[color]; start=time.monotonic(); y=proc(images=Image.open(p/'qa/ocr'/f'{color}.png'),return_tensors='pt');grid=y['image_grid_thw']; count=int(grid.prod())//4
 text=tok.apply_chat_template([{'role':'user','content':[{'type':'image'},{'type':'text','text':prompt}]}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
 ids=tok.encode(text,add_special_tokens=False); at=ids.index(248056); ids[at:at+1]=[248056]*count; ids=torch.tensor([ids]); mm=(ids==248056).long()
 with torch.inference_mode():
  result=model(input_ids=ids,pixel_values=y['pixel_values'].to(torch.bfloat16),image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=mm,use_cache=False)
 token=int(result.logits[0,-1].argmax()); answer=tok.decode([token]); row={'case':color,'expected':{'hello':'HELLO WORLD','numbers':'123456','chinese':'你好世界'}[color],'official_first_token_id':token,'official_first_token':answer,'first_token_match':None,'seconds':time.monotonic()-start,'scope':'first token only; not complete answer'};rows.append(row)
 (p/'qa/official_ocr_first_tokens.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(row),flush=True)
