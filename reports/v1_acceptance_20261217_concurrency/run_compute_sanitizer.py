import http.client,json,os,pathlib,secrets,signal,socket,subprocess,time
P=pathlib.Path(__file__).parent;binary='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve';model='/app/shuwen/model/Qwen3.6-35B-A3B';key=secrets.token_hex(32)
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key;env['CUDA_VISIBLE_DEVICES']='0'
cmd=['compute-sanitizer','--tool','memcheck','--target-processes','all','--injection-path','/usr/lib/nvidia-cuda-toolkit/compute-sanitizer','--error-exitcode','99','--log-file',str(P/'compute_sanitizer.log'),binary,'--model',model,'--port',str(port)]
result={'command':cmd,'status':'BLOCKED'}
with (P/'compute_sanitizer_server.log').open('x') as f:
 p=subprocess.Popen(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 try:
  for _ in range(450):
   if p.poll() is not None:result['reason']='sanitizer exited before server readiness';break
   try:
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET','/health',headers={'Authorization':'Bearer '+key});r=c.getresponse();r.read();c.close()
    if r.status==200:
     result['readiness']=200;break
   except OSError:pass
   time.sleep(.1)
  else:result['reason']='server readiness timeout after 45 seconds'
  if result.get('readiness')==200:
   c=http.client.HTTPConnection('127.0.0.1',port,timeout=300);body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':5}
   try:
    c.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+key,'Content-Type':'application/json'});r=c.getresponse();result['inference']={'status':r.status,'body':r.read().decode(errors='replace')};result['reason']='inference attempted; sanitizer log requires review after shutdown'
   except Exception as e:result['reason']='inference exception '+type(e).__name__+': '+str(e)
   finally:c.close()
 finally:
  if p.poll() is None:
   os.killpg(p.pid,signal.SIGTERM)
   try:p.wait(timeout=20)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
  result['exit_code']=p.returncode
  log=P/'compute_sanitizer.log'
  if log.exists():result['sanitizer_log']=log.read_text(errors='replace')
  with (P/'compute_sanitizer_result.json').open('x') as f:json.dump(result,f,indent=2)
  print('compute sanitizer',result['status'],result.get('reason'),result['exit_code'],flush=True)
