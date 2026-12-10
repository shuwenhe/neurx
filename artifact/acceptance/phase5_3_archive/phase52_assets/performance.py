import json, os, pathlib, subprocess, threading, time
ROOT=pathlib.Path('/app/shuwen/neurx'); OUT=pathlib.Path('/tmp/neurx_phase52_assets'); IMAGE=OUT/'apple_fruit.jpg'; MODEL='/app/shuwen/model/Qwen3.6-35B-A3B'; prompt='What is the dominant color of the main fruit? Answer with one word.\n'
for pixels in (65536,131072,262144):
 path=OUT/f'perf_{pixels}.json'
 if path.exists(): raise RuntimeError(f'refusing overwrite: {path}')
 baseline=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free','--format=csv,noheader,nounits'],text=True).strip()
 cmd=['python3','scripts/qwen35_image_chat.py',str(IMAGE),'--model',MODEL,'--max-pixels',str(pixels),'--max-new-tokens','8','--binary','artifact/build/qwen35_native/qwen35_vision_chat']
 started=time.monotonic(); p=subprocess.Popen(cmd,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True); peaks={'gpu_total_mib':0,'process_gpu_mib':0,'cpu_rss_kib':0}; done=False
 def monitor():
  while not done:
   try:
    used=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).splitlines()[0]); peaks['gpu_total_mib']=max(peaks['gpu_total_mib'],used)
    children=pathlib.Path(f'/proc/{p.pid}/task/{p.pid}/children').read_text().split(); ids={str(p.pid),*children}
    for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,used_memory','--format=csv,noheader,nounits'],text=True).splitlines():
     parts=[x.strip() for x in line.split(',')]
     if parts[0] in ids and parts[1].isdigit(): peaks['process_gpu_mib']=max(peaks['process_gpu_mib'],int(parts[1]))
    rss=0
    for pid in ids:
     try:
      for line in pathlib.Path(f'/proc/{pid}/status').read_text().splitlines():
       if line.startswith('VmRSS:'): rss+=int(line.split()[1])
     except OSError: pass
    peaks['cpu_rss_kib']=max(peaks['cpu_rss_kib'],rss)
   except (OSError,ValueError,subprocess.SubprocessError): pass
   time.sleep(0.5)
 t=threading.Thread(target=monitor,daemon=True);t.start(); stdout,stderr=p.communicate(prompt*3);done=True;t.join(3)
 row={'image':str(IMAGE),'max_pixels':pixels,'command':cmd,'prompts':3,'start_baseline_used_free_mib':baseline,'wall_s':time.monotonic()-started,'exit_code':p.returncode,'stdout':stdout,'stderr':stderr,'peak_sampled':peaks,'note':'first prompt is a new process with warm OS cache unknown; later prompts reuse the same session; sampling is approximate'}
 path.write_text(json.dumps(row,indent=2)+'\n');print(json.dumps(row),flush=True)
 if p.returncode: break
