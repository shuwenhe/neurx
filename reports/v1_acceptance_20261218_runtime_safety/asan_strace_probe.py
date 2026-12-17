import datetime, http.client, json, os, pathlib, secrets, socket, subprocess, threading, time
P=pathlib.Path(__file__).parent;B='/tmp/neurx-acceptance-20261217-asan/neurx_serve';M='/app/shuwen/model/Qwen3.6-35B-A3B';key=secrets.token_hex(32)
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key;env['CUDA_VISIBLE_DEVICES']='0';env['ASAN_OPTIONS']='detect_leaks=1:halt_on_error=1'
cmd=['strace','-f','-o',str(P/'asan_failed_syscalls.log'),'-e','trace=mmap,brk','-e','status=failed',B,'--model',M,'--port',str(port)];samples=[];stop=threading.Event(); start=time.monotonic()
def sample():
 while not stop.is_set():
  try:
   stat=pathlib.Path(f'/proc/{p.pid}/status').read_text();mem={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in stat.splitlines() if line.startswith(('VmSize:','VmRSS:','VmPeak:','VmHWM:','VmSwap:'))}
   gpu=subprocess.run(['nvidia-smi','--query-gpu=memory.used,memory.free','--format=csv,noheader,nounits'],text=True,capture_output=True).stdout.strip();samples.append({'elapsed_s':time.monotonic()-start,'process':mem,'gpu_global_mib':gpu})
  except (OSError,ValueError):pass
  stop.wait(.25)
with (P/'asan_strace_server.log').open('x') as f:
 p=subprocess.Popen(cmd,env=env,stdout=f,stderr=subprocess.STDOUT);thread=threading.Thread(target=sample);thread.start();result={'command':cmd,'asan_options':env['ASAN_OPTIONS'],'samples':samples}
 try:
  for _ in range(600):
   if p.poll() is not None:raise RuntimeError('server exited '+str(p.returncode))
   try:
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET','/health',headers={'Authorization':'Bearer '+key});r=c.getresponse();r.read();c.close()
    if r.status==200:break
   except OSError:pass
   time.sleep(.1)
  else:raise TimeoutError('health')
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=300);body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'max_tokens':5,'temperature':0};c.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+key,'Content-Type':'application/json'});r=c.getresponse();result['http_status']=r.status;result['body']=r.read().decode(errors='replace');c.close()
 except Exception as e:result['exception']=type(e).__name__+': '+str(e)
 finally:
  stop.set();thread.join();p.terminate()
  try:p.wait(timeout=20)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  result['server_exit']=p.returncode;result['elapsed_s']=time.monotonic()-start
  with (P/'01_asan_strace_reproduction.json').open('x') as out:json.dump(result,out,indent=2)
  print('ASan',result.get('http_status'),result.get('body',result.get('exception')),'samples',len(samples),flush=True)
