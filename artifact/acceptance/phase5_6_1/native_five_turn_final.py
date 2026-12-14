import hashlib,json,re,subprocess,time
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'phase5_6';root=p.parents[2];model='/app/shuwen/model/Qwen3.6-35B-A3B';binary=root/'artifact/build/qwen35_native/qwen35_vision_chat';out=p/'qa';text=root/'artifact/acceptance/qwen35_vision/text_card.jpg';red=root/'artifact/acceptance/qwen35_vision/red_card.jpg';rows=[]
cases=[{'case':'text_default_800_patch','image':text,'prompts':['Read the text exactly as shown in the image.'],'budget':4,'max_pixels':None,'expected':'BLUE 42'}, {'case':'text_262144','image':text,'prompts':['Read the text exactly as shown in the image.'],'budget':4,'max_pixels':262144,'expected':'BLUE 42'}, {'case':'red_five_turn','image':red,'prompts':['What color is this image? Answer one word.','What is the dominant color? Answer one word.','Is the main color red or blue? Answer one word.','Repeat the color in English, one word.','请只用一个中文词回答图片的颜色。'],'budget':8,'max_pixels':65536,'expected':'red, red, red, red, 红色'}]
for case in cases[2:]:
 cmd=[str(binary),'--native-image',model,str(case['image']),str(case['budget'])]
 if case['max_pixels'] is not None:cmd.append(str(case['max_pixels']))
 start=time.monotonic();r=subprocess.run(cmd,cwd=root,input='\n'.join(case['prompts'])+'\n',text=True,capture_output=True)
 row={**{k:v for k,v in case.items() if k!='image'},'image':str(case['image']),'image_sha256':hashlib.sha256(case['image'].read_bytes()).hexdigest(),'stdout_raw':r.stdout,'stderr':r.stderr,'exit':r.returncode,'wall_seconds':time.monotonic()-start,'official_answer':'NOT RUN','peak_vram':'NOT SAMPLED'};rows.append(row);((p.parent/'phase5_6_1'/'native_five_turn_final.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
