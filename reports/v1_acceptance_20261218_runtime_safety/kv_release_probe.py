import concurrent.futures,datetime,http.client,json,os,pathlib,secrets,socket,struct,subprocess,time
P=pathlib.Path(__file__).parent;B='/tmp/neurx-runtime-safety-diag-kv-release/neurx_serve';M='/app/shuwen/model/Qwen3.6-35B-A3B';keys={'A':secrets.token_hex(32),'B':secrets.token_hex(32)};env=os.environ.copy();env.pop('NEURX_API_KEY',None);env['NEURX_API_KEYS']=json.dumps({'tenant-a':keys['A'],'tenant-b':keys['B']});env['CUDA_VISIBLE_DEVICES']='0';s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
def req(method,path,tenant='A',body=None,rid=None,timeout=300):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout);headers={'Authorization':'Bearer '+keys[tenant]}
 if body is not None:headers['Content-Type']='application/json';body=json.dumps(body)
 if rid:headers['X-NeurX-Request-ID']=rid
 t=time.monotonic()
 try:c.request(method,path,body,headers);r=c.getresponse();return {'status':r.status,'body':r.read().decode(errors='replace'),'latency_s':time.monotonic()-t}
 except Exception as e:return {'error':type(e).__name__+': '+str(e),'latency_s':time.monotonic()-t}
 finally:c.close()
def chat(tenant,rid):
 r=req('POST','/v1/chat/completions',tenant,{'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'What is 2 + 3? Answer with the number only.'}],'temperature':0,'max_tokens':1},rid)
 try:r['text']=json.loads(r['body'])['choices'][0]['message']['content'].strip()
 except (KeyError,ValueError,TypeError,IndexError):r['text']=None
 return r
def metrics(tenant='A'):
 r=req('GET','/metrics',tenant,timeout=3)
 if r.get('status')!=200:raise RuntimeError('metrics '+str(r))
 return {k:float(v) for k,v in (line.split() for line in r['body'].splitlines())}
def wait(k,n,timeout=60):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  m=metrics()
  if m.get(k)==n:return m
  time.sleep(.05)
 raise TimeoutError(f'{k}={n} not observed: {m}')
def save(name,d): (P/name).write_text(json.dumps(d,indent=2))
result={'command':[B,'--model',M,'--port',str(port)],'status':'PENDING','scenarios':{},'sequential':[]};start=time.monotonic()
with (P/'kv_release_stdout.log').open('x') as out,(P/'kv_release_stderr.log').open('x') as err:
 p=subprocess.Popen(result['command'],env=env,stdout=out,stderr=err)
 try:
  for _ in range(600):
   if req('GET','/health',timeout=1).get('status')==200:break
   if p.poll() is not None:raise RuntimeError('server exited')
   time.sleep(.1)
  else:raise TimeoutError('health')
  result['initial']=metrics();normal=chat('A','normal');wait('neurx_test_registry_entries',0);result['scenarios']['normal']={'response':normal,'after':metrics()};save('03_registry_cleanup_kv_release.json',result)
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   a=pool.submit(chat,'A','queue-active');wait('neurx_active_requests',1);b=pool.submit(chat,'B','queue-cancel');wait('neurx_queued_requests',1)
   before={'A':metrics('A'),'B':metrics('B')};cancel=req('POST','/v1/requests/queue-cancel/cancel','B');bresult=b.result();aresult=a.result();wait('neurx_test_registry_entries',0)
  result['scenarios']['queued_cancel']={'before':before,'cancel':cancel,'cancelled':bresult,'active':aresult,'after':metrics()};save('03_registry_cleanup_kv_release.json',result)
  with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
   a=pool.submit(chat,'A','active-cancel');wait('neurx_active_requests',1);before=metrics();cancel=req('POST','/v1/requests/active-cancel/cancel');ares=a.result();wait('neurx_test_registry_entries',0)
  result['scenarios']['active_cancel']={'before':before,'cancel':cancel,'response':ares,'after':metrics()};save('03_registry_cleanup_kv_release.json',result)
  payload=json.dumps({'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Count from 1 to 20.'}],'temperature':0,'max_tokens':40,'stream':True}).encode();sock=socket.create_connection(('127.0.0.1',port));sock.settimeout(180);headers=f'POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {keys["A"]}\r\nContent-Type: application/json\r\nX-NeurX-Request-ID: disconnect\r\nContent-Length: {len(payload)}\r\n\r\n'.encode();sock.sendall(headers+payload);wait('neurx_active_requests',1);data=b''
  while b'"content"' not in data:
   part=sock.recv(8192)
   if not part:break
   data+=part
  saw_content=b'"content"' in data;sock.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0));sock.close();wait('neurx_test_registry_entries',0,120);result['scenarios']['disconnect']={'saw_content':saw_content,'after':metrics()};save('03_registry_cleanup_kv_release.json',result)
  resets=[]
  for j in range(3):
   before_response=chat('A',f'reset-warm-{j}');wait('neurx_test_registry_entries',0);before_reset=metrics()
   with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
    running=pool.submit(chat,'A',f'reset-cancel-{j}');wait('neurx_active_requests',1);reply=req('POST',f'/v1/requests/reset-cancel-{j}/cancel');cancelled=running.result();wait('neurx_test_registry_entries',0)
   resets.append({'before_response':before_response,'before_reset':before_reset,'cancel':reply,'cancelled':cancelled,'after_reset':metrics()})
  result['repeated_resets']=resets;save('03_registry_cleanup_kv_release.json',result)
  print('repeated reset scenarios recorded',flush=True)
  for i in range(10):
   response=chat('A',f'repeat-{i:03d}');wait('neurx_test_registry_entries',0);after=metrics();result['sequential'].append({'id':f'repeat-{i:03d}','response':response,'after':after});save('03_registry_cleanup_kv_release.json',result)
   if (i+1)%10==0:print('sequential',i+1,'nonmatching',sum(x['response'].get('text')!='5' or x['response'].get('status')!=200 for x in result['sequential']),flush=True)
  import threading,sys
  gate=threading.Barrier(10)
  def client(i):gate.wait();return chat('A',f'regression-10-{i:02d}')
  with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:ten=list(pool.map(client,range(10)))
  wait('neurx_test_registry_entries',0);regression={'concurrent_10':ten,'metrics_after':metrics()}
  try:
   sys.path.insert(0,'/app/shuwen/neurx/reports/v1_acceptance_20261217_concurrency')
   from sdk_checks import run as sdk_run
   regression['sdk']=sdk_run('http://127.0.0.1:'+str(port)+'/v1',keys['A'])
  except Exception as e:regression['sdk_error']=type(e).__name__+': '+str(e)
  save('07_regression_results.json',regression)
  print('10 client and SDK regressions recorded',flush=True)
  result['status']='EXECUTED';result['server_alive']=p.poll() is None
 except Exception as e:result['exception']=type(e).__name__+': '+str(e)
 finally:
  result['duration_s']=time.monotonic()-start;p.terminate()
  try:p.wait(timeout=15)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  result['server_exit']=p.returncode;err.flush();result['shutdown_log']=(P/'kv_release_stderr.log').read_text(errors='replace').splitlines()[-5:];save('03_registry_cleanup_kv_release.json',result)
  cache={'status':'PARTIAL','scenario_snapshots':{k:v.get('after') for k,v in result['scenarios'].items()},'sequential_snapshots':[x['after'] for x in result['sequential']],'limitations':['Cache tokens are session stack length. KV counters count live full-attention key/value allocations and bytes; model allocated bytes include all model allocations.','Counters cover full-attention key/value buffers only; they do not include DeltaNet recurrent state or other model allocations.','The diagnostic does not establish physical cache byte erasure or multi-session behavior.']};save('04_kv_cache_release.json',cache)
  print('lifecycle final',result['status'],len(result['sequential']),result.get('exception'),flush=True)
