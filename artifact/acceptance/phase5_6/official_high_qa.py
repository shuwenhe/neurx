import json,time
from pathlib import Path
import numpy as np,torch
from PIL import Image
from transformers import Qwen3_5MoeForConditionalGeneration,AutoTokenizer
from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor
p=Path(__file__).resolve().parent; model_dir='/app/shuwen/model/Qwen3.6-35B-A3B'; out=p/'official_high';out.mkdir(exist_ok=True);torch.set_num_threads(2);t0=time.monotonic()
proc=Qwen2VLImageProcessor.from_pretrained(model_dir,local_files_only=True);tok=AutoTokenizer.from_pretrained(model_dir,local_files_only=True);im=Image.open('artifact/acceptance/qwen35_vision/text_card.jpg').convert('RGB');z=proc(images=im,return_tensors='pt');grid=z['image_grid_thw'];count=int(grid.prod())//4
text=tok.apply_chat_template([{'role':'user','content':[{'type':'image'},{'type':'text','text':'Read the text exactly as shown in the image.'}]}],tokenize=False,add_generation_prompt=True,enable_thinking=False);ids=tok.encode(text,add_special_tokens=False);at=ids.index(248056);ids[at:at+1]=[248056]*count;ids=torch.tensor([ids]);print('grid',grid.tolist(),'tokens',ids.shape[1],flush=True)
model=Qwen3_5MoeForConditionalGeneration.from_pretrained(model_dir,local_files_only=True,torch_dtype=torch.bfloat16,device_map='auto',max_memory={'cpu':'10GiB'},offload_folder=str(out/'offload'),low_cpu_mem_usage=True).eval();tokens=[]
with torch.inference_mode():
 for step in range(4):
  y=model(input_ids=ids,pixel_values=z['pixel_values'].to(torch.bfloat16),image_grid_thw=grid,attention_mask=torch.ones_like(ids),mm_token_type_ids=(ids==248056).long(),use_cache=False);logits=y.logits[0,-1].float().cpu().numpy();logits.astype('<f4').tofile(out/f'logits_{step}.f32');token=int(logits.argmax());tokens.append(token);ids=torch.cat([ids,torch.tensor([[token]])],dim=1);print('step',step,'token',token,'seconds',time.monotonic()-t0,flush=True)
result={'grid':grid.tolist(),'ids':tokens,'text':tok.decode(tokens,skip_special_tokens=True),'seconds':time.monotonic()-t0,'generation':'full-prefix recompute without cache','budget':4};(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False),flush=True)
