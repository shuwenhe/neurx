import http.client,json,os,pathlib,secrets,signal,socket,subprocess,time
P=pathlib.Path(__file__).parent;key=secrets.token_hex(32);s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key;env['CUDA_VISIBLE_DEVICES']='0';env['ASAN_OPTIONS']='detect_leaks=1:halt_on_error=1'
cmd=['gdb','-batch','-x',str(P/'asan_throw_trace_detail.gdb'),'--args','/tmp/neurx-acceptance-20261217-asan/neurx_serve','--model','/app/shuwen/model/Qwen3.6-35B-A3B','--port',str(port)];result={'command':cmd}
with (P/'asan_gdb_detail.log').open('x') as out:
 p=subprocess.Popen(cmd,env=env,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
 try:
  for _ in range(600):
   if p.poll() is not None:raise RuntimeError('gdb exited '+str(p.returncode))
   try:
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET','/health',headers={'Authorization':'Bearer '+key});r=c.getresponse();r.read();c.close()
    if r.status==200:break
   except OSError:pass
   time.sleep(.1)
  else:raise TimeoutError('health')
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=120);c.request('POST','/v1/chat/completions',json.dumps({'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':5}),{'Authorization':'Bearer '+key,'Content-Type':'application/json'});r=c.getresponse();result['status']=r.status;result['body']=r.read().decode();c.close()
 except Exception as e:result['error']=type(e).__name__+': '+str(e)
 finally:
  if p.poll() is None:
   os.killpg(p.pid,signal.SIGTERM)
   try:p.wait(timeout=10)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
  result['exit_code']=p.returncode
  with (P/'01_asan_gdb_detail.json').open('x') as f:json.dump(result,f,indent=2)
  print('gdb attempt:',result.get('status'),result.get('error'),flush=True)
