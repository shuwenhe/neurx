import http.client,json,os,pathlib,secrets,socket,subprocess,time
P=pathlib.Path(__file__).parent;binary='/tmp/neurx-acceptance-20261217-ubsan/neurx_serve';model='/app/shuwen/model/Qwen3.6-35B-A3B';key=secrets.token_hex(32);s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key;env['CUDA_VISIBLE_DEVICES']='0';env['UBSAN_OPTIONS']='halt_on_error=1:print_stacktrace=1'
result={'command':[binary,'--model',model,'--port',str(port)],'ubsan_options':env['UBSAN_OPTIONS'],'status':'BLOCKED'}
with (P/'ubsan_real_server.log').open('x') as f:
 p=subprocess.Popen(result['command'],env=env,stdout=f,stderr=subprocess.STDOUT)
 try:
  for _ in range(600):
   if p.poll() is not None:result['reason']='server exited before readiness';break
   try:
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET','/health',headers={'Authorization':'Bearer '+key});r=c.getresponse();r.read();c.close()
    if r.status==200:result['readiness']=200;break
   except OSError:pass
   time.sleep(.1)
  else:result['reason']='server readiness timeout'
  if result.get('readiness')==200:
   c=http.client.HTTPConnection('127.0.0.1',port,timeout=300);body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':5}
   try:
    c.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+key,'Content-Type':'application/json'});r=c.getresponse();result['inference']={'status':r.status,'body':r.read().decode(errors='replace')};result['reason']='inference attempted; UBSan log and shutdown require review'
   except Exception as e:result['reason']='inference exception '+type(e).__name__+': '+str(e)
   finally:c.close()
 finally:
  if p.poll() is None:
   p.terminate()
   try:p.wait(timeout=30)
   except subprocess.TimeoutExpired:p.kill();p.wait()
  result['exit_code']=p.returncode
  with (P/'ubsan_real_result.json').open('x') as f:json.dump(result,f,indent=2)
  print('UBSan real model',result['status'],result.get('reason'),result['exit_code'],flush=True)
