import json,subprocess,time,threading,os,signal,fcntl
from pathlib import Path
root=Path('/app/shuwen/neurx'); out=root/'artifact/acceptance/phase5_4'; lock=open('/tmp/neurx_phase54_gpu.lock','w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def model_processes():
 result=[]
 for pid in os.listdir('/proc'):
  if not pid.isdigit():continue
  try:
   raw=Path('/proc',pid,'cmdline').read_bytes().split(b'\0');name=os.path.basename(raw[0].decode(errors='replace'))
   if name.startswith(('qwen35_vision_chat','qwen35_vision_capture','qwen35_vision_cache8')):result.append(int(pid))
  except OSError:pass
 return result
for pixels in (65536,131072):
 for i in (2,3):
  target=out/f'perf_{pixels}_run_{i}.json'
  if target.exists():raise SystemExit('refusing overwrite '+str(target))
  busy=model_processes();print('preflight',pixels,i,busy,flush=True)
  if busy:raise SystemExit('other model present')
  baseline=subprocess.check_output(['nvidia-smi','--query-gpu=memory.total,memory.used,memory.free','--format=csv,noheader,nounits'],text=True).strip()
  cmd=['python3','scripts/qwen35_image_chat.py','/tmp/neurx_phase52_assets/apple_fruit.jpg','--model','/app/shuwen/model/Qwen3.6-35B-A3B','--max-pixels',str(pixels),'--max-new-tokens','8','--binary','artifact/build/qwen35_native/qwen35_vision_chat'];start=time.monotonic();p=subprocess.Popen(cmd,cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True);peak={'gpu_total_mib':0,'process_mib':0,'cpu_rss_kib':0};stop=False;conflicts=[]
  def monitor():
   while not stop:
    try:
     children=Path(f'/proc/{p.pid}/task/{p.pid}/children').read_text().split();ids={p.pid,*map(int,children)}; other=[x for x in model_processes() if x not in ids]
     if other:conflicts.extend(other);os.killpg(p.pid,signal.SIGTERM);return
     peak['gpu_total_mib']=max(peak['gpu_total_mib'],int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).splitlines()[0]));rss=0
     for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,used_memory','--format=csv,noheader,nounits'],text=True).splitlines():
      z=[s.strip() for s in line.split(',')]
      if z[0].isdigit() and int(z[0]) in ids and z[1].isdigit():peak['process_mib']=max(peak['process_mib'],int(z[1]))
     for pid in ids:
      try:
       for line in Path(f'/proc/{pid}/status').read_text().splitlines():
        if line.startswith('VmRSS:'):rss+=int(line.split()[1])
      except OSError:pass
     peak['cpu_rss_kib']=max(peak['cpu_rss_kib'],rss)
    except (OSError,ValueError,subprocess.SubprocessError):pass
    time.sleep(.5)
  t=threading.Thread(target=monitor,daemon=True);t.start();stdout,stderr=p.communicate('What is the dominant color of the main fruit? Answer with one word.\n');stop=True;t.join(5)
  row={'run':i,'max_pixels':pixels,'command':cmd,'baseline_total_used_free_mib':baseline,'stdout':stdout,'stderr':stderr,'exit_code':p.returncode,'wall_s':time.monotonic()-start,'sampled_peaks':peak,'external_conflicts':conflicts,'cache_state':'OS page cache not cleared; each request a new process'};target.write_text(json.dumps(row,indent=2)+'\n');print(json.dumps(row),flush=True)
  if p.returncode or conflicts:raise SystemExit('stopping after failure or competing process')
