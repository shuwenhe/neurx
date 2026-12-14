import hashlib,json,re,subprocess,threading,time
from pathlib import Path
p=Path(__file__).resolve().parent; root=p.parents[2]; model='/app/shuwen/model/Qwen3.6-35B-A3B'; binary=root/'artifact/build/qwen35_native/qwen35_vision_chat';out=p/'qa'; prompt='What is the main subject in the image? Answer with one word.'; rows=[]
for color in ['cat','car','golden_direct']:
 image=out/'photos'/f'{color}.jpg'; cmd=[str(binary),'--native-image',model,str(image),'4','65536'];start=time.monotonic()
 proc=subprocess.Popen(cmd,cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True); peak=[0]
 def sample():
  while proc.poll() is None:
   result=subprocess.run(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
   for line in result.stdout.splitlines():
    parts=[x.strip() for x in line.split(',')]
    if len(parts)==2 and parts[0].isdigit() and int(parts[0])==proc.pid and parts[1].isdigit(): peak[0]=max(peak[0],int(parts[1]))
   time.sleep(1)
 monitor=threading.Thread(target=sample,daemon=True);monitor.start();stdout,stderr=proc.communicate(prompt+'\n');monitor.join();m=re.search(r'generated_tokens=(\d+).*ttft_s=([\d.]+).*decode_tokens_per_s=([\d.]+)',stderr)
 row={'case':color,'expected':{'cat':'cat','car':'car','golden_direct':'dog'}[color],'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),'stdout_raw':stdout,'stderr':stderr,'exit':proc.returncode,'exact_normalized':stdout.strip().lower()=={'cat':'cat','car':'car','golden_direct':'dog'}[color],'generated_tokens':int(m.group(1)) if m else None,'budget':4,'truncated_possible':int(m.group(1))==4 if m else None,'ttft_s':float(m.group(2)) if m else None,'decode_tokens_per_s':float(m.group(3)) if m else None,'peak_process_vram_sampled_mib':peak[0],'wall_seconds':time.monotonic()-start};rows.append(row)
 (out/'native_photos.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(row),flush=True)
