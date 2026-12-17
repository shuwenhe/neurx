import concurrent.futures,http.client,json,os,pathlib,secrets,signal,socket,subprocess,time
P=pathlib.Path(__file__).parent;binary='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve';model='/app/shuwen/model/Qwen3.6-35B-A3B';key=secrets.token_hex(32);s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key;env['CUDA_VISIBLE_DEVICES']='0'
cmd=['compute-sanitizer','--tool','memcheck','--leak-check','full','--target-processes','all','--injection-path','/tmp/neurx-runtime-safety-sanitizer','--error-exitcode','99','--log-file',str(P/'compute_real_memcheck_leak.log'),binary,'--model',model,'--port',str(port)];result={'command':cmd,'status':'PENDING'};start=time.monotonic()
def req(method,path,body=None,rid=None,timeout=900):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout);h={'Authorization':'Bearer '+key}
 if body is not None:h['Content-Type']='application/json';body=json.dumps(body)
 if rid:h['X-NeurX-Request-ID']=rid
 try:c.request(method,path,body,h);r=c.getresponse();return {'status':r.status,'body':r.read().decode(errors='replace')}
 except Exception as e:return {'error':type(e).__name__+': '+str(e)}
 finally:c.close()
def chat(rid):return req('POST','/v1/chat/completions',{'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':5},rid)
def find_child(root):
 records={}
 for d in pathlib.Path('/proc').iterdir():
  if not d.name.isdigit():continue
  try:
   raw=(d/'stat').read_text();rest=raw[raw.rfind(')')+2:].split();ppid=int(rest[1]);args=(d/'cmdline').read_bytes().split(b'\0')[0].decode(errors='replace');records[int(d.name)]=(ppid,args)
  except (OSError,ValueError,IndexError):pass
 descendants={root};changed=True
 while changed:
  changed=False
  for pid,(ppid,args) in records.items():
   if ppid in descendants and pid not in descendants:descendants.add(pid);changed=True
 return [pid for pid in descendants if pid in records and records[pid][1]==binary]
with (P/'compute_real_memcheck_leak_server.log').open('x') as out:
 p=subprocess.Popen(cmd,env=env,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
 try:
  for _ in range(900):
   if p.poll() is not None:raise RuntimeError('sanitizer exited '+str(p.returncode))
   if req('GET','/health',timeout=1).get('status')==200:break
   time.sleep(.1)
  else:raise TimeoutError('server readiness')
  result['readiness']=200;print('compute real ready, starting inference',flush=True);result['inference']=chat('sanitizer-warm')
  if result['inference'].get('status')==200:
   with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
    f=pool.submit(chat,'sanitizer-cancel');deadline=time.monotonic()+60
    while time.monotonic()<deadline:
     m=req('GET','/metrics',timeout=5)
     if m.get('status')==200 and 'neurx_active_requests 1' in m['body']:break
     time.sleep(.1)
    else:raise TimeoutError('active request not observed')
    result['cancel']=req('POST','/v1/requests/sanitizer-cancel/cancel',timeout=30);result['cancelled_inference']=f.result()
  print('compute real inference result',result['inference'].get('status'),flush=True)
 except Exception as e:result['error']=type(e).__name__+': '+str(e)
 finally:
  if p.poll() is None:
   children=find_child(p.pid);result['target_pids']=children
   for pid in children:
    try:os.kill(pid,signal.SIGTERM)
    except ProcessLookupError:pass
   try:p.wait(timeout=60)
   except subprocess.TimeoutExpired:
    result['forced_group_shutdown']=True;os.killpg(p.pid,signal.SIGTERM)
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
  result['exit_code']=p.returncode;result['duration_s']=time.monotonic()-start;log=P/'compute_real_memcheck_leak.log'
  if log.exists():result['sanitizer_log']=log.read_text(errors='replace')
  result['status']='PENDING'
  with (P/'compute_real_memcheck_leak.json').open('x') as f:json.dump(result,f,indent=2)
  print('compute real finished',result.get('inference',{}).get('status'),result.get('error'),p.returncode,flush=True)
