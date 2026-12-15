from pathlib import Path
import subprocess,time,json,hashlib,os,datetime
root=Path.cwd(); out=root/'artifact/acceptance/phase6_continuation'; b=root/'artifact/build/qwen35_native/qwen35_vision_chat'; image=root/'artifact/acceptance/qwen35_vision/red_card.jpg'; model='/app/shuwen/model/Qwen3.6-35B-A3B'
for budget in (32768,131072,262144):
 f=out/f'budget_{budget}.json'
 if f.exists(): raise RuntimeError(f'refusing to overwrite {f}')
 cmd=[str(b),'--native-image',model,str(image),'4',str(budget)]; start=time.monotonic(); ts=datetime.datetime.now().astimezone().isoformat(); p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True); p.stdin.write('What is the dominant color? Answer with one word.\n');p.stdin.close(); peak=0;rss=0;device=0
 while p.poll() is None:
  q=subprocess.run(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
  for line in q.stdout.splitlines():
   try:
    pid,mem=map(int,line.split(','));peak=max(peak,mem if pid==p.pid else 0)
   except ValueError: pass
  q=subprocess.run(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],capture_output=True,text=True)
  try: device=max(device,int(q.stdout.splitlines()[0]))
  except (ValueError,IndexError): pass
  try:
   for line in Path(f'/proc/{p.pid}/status').read_text().splitlines():
    if line.startswith('VmRSS:'): rss=max(rss,int(line.split()[1]))
  except FileNotFoundError: pass
  time.sleep(1)
 stdout=p.stdout.read();stderr=p.stderr.read(); row={'budget':budget,'command':cmd,'start':ts,'end':datetime.datetime.now().astimezone().isoformat(),'pid':p.pid,'exit':p.returncode,'elapsed_s':time.monotonic()-start,'stdout':stdout,'stderr':stderr,'sampled_process_peak_mib':peak,'sampled_device_peak_mib':device,'sampled_rss_kib':rss,'binary_sha256':hashlib.sha256(b.read_bytes()).hexdigest(),'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest()};f.write_text(json.dumps(row,indent=2)+'\n');print(json.dumps(row),flush=True)
