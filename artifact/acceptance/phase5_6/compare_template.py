import json
from pathlib import Path
import numpy as np
from transformers import AutoTokenizer
p=Path(__file__).resolve().parent
model='/app/shuwen/model/Qwen3.6-35B-A3B'
tok=AutoTokenizer.from_pretrained(model,local_files_only=True)
messages=[{'role':'user','content':[{'type':'image'},{'type':'text','text':'Read the text exactly as shown in the image.'}]}]
try:
    text=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
    marker=tok.convert_tokens_to_ids('<|image_pad|>')
    ids=tok.encode(text,add_special_tokens=False)
    at=ids.index(marker);ids[at:at+1]=[marker]*55
    native=np.fromfile(p/'capture/input_ids.i32',dtype='<i4').tolist()
    result={'official_len':len(ids),'native_len':len(native),'exact':ids==native,'first_differences':[{'index':i,'official':a,'native':b} for i,(a,b) in enumerate(zip(ids,native)) if a!=b][:10], 'official_template':text}
    (p/'template_comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n'); print(json.dumps(result,ensure_ascii=False,indent=2))
except Exception as e:
    (p/'template_comparison.json').write_text(json.dumps({'error':repr(e)},indent=2)+'\n');raise
