from pathlib import Path
import json,subprocess,re,time,threading
p=Path(__file__).resolve().parent;root=p.parents[2];old=p.parent/'phase5_6';model='/app/shuwen/model/Qwen3.6-35B-A3B';b=p/'token_trace_chat';out=p/'native_p0_token_traces';out.mkdir(exist_ok=False);rows=[]
cases=[]
for name in ('cat','car','golden_direct'):cases.append((name,old/'qa/photos'/f'{name}.jpg',['What is the main subject in the image? Answer with one word.'],4))
for name in ('red','green','blue','white','black','yellow'):cases.append(('color_'+name,old/'qa/colors'/f'{name}.png',['What is the dominant color in this image? Answer with one word.'],4))
for name,prompt in [('hello','Read the text exactly as shown in the image.'),('numbers','Read the digits exactly as shown in the image.'),('chinese','请准确识别图片中的文字，只输出文字。'),('relations','What color is the square and where is the blue circle relative to it? Answer briefly.')]:cases.append((name,old/'qa/ocr'/f'{name}.png',[prompt],32 if name=='relations' else 16))
cases.append(('red_five_turn',root/'artifact/acceptance/qwen35_vision/red_card.jpg',['What color is this image? Answer one word.','What is the dominant color? Answer one word.','Is the main color red or blue? Answer one word.','Repeat the color in English, one word.','请只用一个中文词回答图片的颜色。'],8))
for name,image,prompts,budget in cases:
 t=time.monotonic();proc=subprocess.Popen([str(b),'--native-image',model,str(image),str(budget),'65536'],cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);peak=[0]
 def sample():
  while proc.poll() is None:
   z=subprocess.run(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
   for line in z.stdout.splitlines():
    x=[v.strip() for v in line.split(',')]
    if len(x)==2 and x[0].isdigit() and int(x[0])==proc.pid and x[1].isdigit():peak[0]=max(peak[0],int(x[1]))
   time.sleep(1)
 monitor=threading.Thread(target=sample,daemon=True);monitor.start();stdout,stderr=proc.communicate('\n'.join(prompts)+'\n');monitor.join();r=subprocess.CompletedProcess(proc.args,proc.returncode,stdout,stderr);turns=[]
 for line in r.stderr.splitlines():
  m=re.fullmatch(r'token_trace_step=(\d+) id=(\d+) eos=(\d+)',line)
  if m:
   step,tid,eos=map(int,m.groups())
   if step==0:turns.append([])
   turns[-1].append({'id':tid,'eos':bool(eos)})
 row={'case':name,'prompts':prompts,'stdout_raw':r.stdout,'stderr':r.stderr,'exit':r.returncode,'turns':turns,'budget':budget,'truncated':[not any(v['eos'] for v in turn) and len(turn)==budget for turn in turns],'peak_process_vram_sampled_mib':peak[0],'wall_seconds':time.monotonic()-t};rows.append(row);(out/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
