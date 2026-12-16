#!/usr/bin/env python3
import json, os, signal, subprocess, time, urllib.error, urllib.request
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r4/neurx_serve')); port=int(os.environ.get('NEURX_TEST_PORT','19025')); base=f'http://127.0.0.1:{port}'
cmd=(['setarch','x86_64','-R'] if os.environ.get('NEURX_NO_ASLR') == '1' else [])+['compute-sanitizer','--tool','memcheck','--target-processes','all','--injection-path','/usr/lib/nvidia-cuda-toolkit/compute-sanitizer','--error-exitcode','99','--log-file',os.environ.get('NEURX_SANITIZER_REPORT','reports/v1_acceptance_20261216_task2_1/compute-sanitizer-r6-report.txt'),binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name','neurx-qwen3.6-35b-a3b','--port',str(port)]
print('command',cmd,flush=True)
with open(os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/compute-sanitizer-r6-server.txt'),'w') as log:
 p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 try:
  end=time.monotonic()+45
  while True:
   if p.poll() is not None: raise RuntimeError(f'compute-sanitizer exited {p.returncode} before readiness')
   try:
    with urllib.request.urlopen(base+'/v1/models',timeout=2) as r: print('models',r.status,r.read().decode(),flush=True)
    break
   except (OSError,urllib.error.URLError):
    if time.monotonic()>=end: raise TimeoutError('service did not become available')
    time.sleep(.3)
  data=json.dumps({'model':'neurx-qwen3.6-35b-a3b','messages':[{'role':'user','content':'Reply with the digit 4.'}],'temperature':0,'max_tokens':1}).encode()
  req=urllib.request.Request(base+'/v1/chat/completions',data,{'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=180) as r:
   result=json.load(r);print('real_response',r.status,result,flush=True);assert r.status==200 and result['choices'][0]['message']['content']
 finally:
  if p.poll() is None:
   os.killpg(p.pid,signal.SIGTERM)
   try:p.wait(timeout=30)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
  print('sanitizer_exit',p.returncode,flush=True)
