import hashlib,json,re,subprocess,time
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'phase5_6';root=p.parents[2];model='/app/shuwen/model/Qwen3.6-35B-A3B';binary=root/'artifact/build/qwen35_native/qwen35_vision_chat';out=p/'qa';rows=[]
cases=[('hello','Read the text exactly as shown in the image.','HELLO WORLD',16),('numbers','Read the digits exactly as shown in the image.','123456',16),('chinese','请准确识别图片中的文字，只输出文字。','你好世界',16),('relations','What color is the square and where is the blue circle relative to it? Answer briefly.','red square; blue circle to the right',32)]
def distance(a,b):
 prev=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  cur=[i]+[0]*len(b)
  for j,y in enumerate(b,1):cur[j]=min(cur[j-1]+1,prev[j]+1,prev[j-1]+(x!=y))
  prev=cur
 return prev[-1]
for name,prompt,expected,budget in cases:
 image=out/'ocr'/f'{name}.png';start=time.monotonic();cmd=[str(binary),'--native-image',model,str(image),str(budget),'65536'];r=subprocess.run(cmd,cwd=root,input=prompt+'\n',text=True,capture_output=True);actual=r.stdout.removesuffix('\n');m=re.search(r'generated_tokens=(\d+).*ttft_s=([\d.]+).*decode_tokens_per_s=([\d.]+)',r.stderr)
 row={'case':name,'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),'prompt':prompt,'expected':expected,'native_raw':r.stdout,'native_text':actual,'exit':r.returncode,'exact_raw':actual==expected,'ocr_cer':distance(expected,actual)/len(expected) if name!='relations' else None,'generated_tokens':int(m.group(1)) if m else None,'budget':budget,'truncated_possible':int(m.group(1))==budget if m else None,'ttft_s':float(m.group(2)) if m else None,'decode_tokens_per_s':float(m.group(3)) if m else None,'wall_seconds':time.monotonic()-start,'stderr':r.stderr,'official_answer':'NOT RUN'};rows.append(row);((p.parent/'phase5_6_1'/'native_ocr_final.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
