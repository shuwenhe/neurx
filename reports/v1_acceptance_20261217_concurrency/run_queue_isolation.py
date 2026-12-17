import concurrent.futures, datetime, http.client, json, os, pathlib, secrets, socket, subprocess, time
P=pathlib.Path(__file__).parent; B='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve'; M='/app/shuwen/model/Qwen3.6-35B-A3B'; keys={'a':secrets.token_hex(32),'b':secrets.token_hex(32)}
s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close()
env=os.environ.copy(); env.pop('NEURX_API_KEY',None); env['NEURX_API_KEYS']=json.dumps({'tenant-a':keys['a'],'tenant-b':keys['b']}); env['CUDA_VISIBLE_DEVICES']='0'
def request(method,path,tenant='a',body=None,rid=None,timeout=300):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout); h={'Authorization':'Bearer '+keys[tenant]}
 if rid:h['X-NeurX-Request-ID']=rid
 if body is not None: h['Content-Type']='application/json'; body=json.dumps(body)
 t=time.monotonic()
 try:
  c.request(method,path,body,h); r=c.getresponse(); result={'status':r.status,'body':r.read().decode(errors='replace'),'latency_s':time.monotonic()-t}
 except Exception as e: result={'status':None,'error':type(e).__name__+': '+str(e),'latency_s':time.monotonic()-t}
 finally:c.close()
 return result
def chat(rid,tenant='a'):
 return request('POST','/v1/chat/completions',tenant,{'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'What is 2 + 3? Reply with the number only.'}],'temperature':0,'max_tokens':5},rid)
def metrics():
 r=request('GET','/metrics'); return {k:float(v) for k,v in (ln.split() for ln in r['body'].splitlines())}
def wait_for(k,n,seconds=20):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  m=metrics()
  if m.get(k)==n:return m
  time.sleep(.03)
 raise RuntimeError('timed out waiting for '+k+'='+str(n)+'; last='+str(m))
def save(name,obj):
 with (P/name).open('x') as f:json.dump(obj,f,indent=2)
with (P/'queue_service_stdout.log').open('x') as out,(P/'queue_service_stderr.log').open('x') as err:
 p=subprocess.Popen([B,'--model',M,'--port',str(port),'--queue-capacity','2','--queue-timeout-ms','2000'],env=env,stdout=out,stderr=err)
 try:
  for _ in range(600):
   if request('GET','/health',timeout=1).get('status')==200:break
   if p.poll() is not None:raise RuntimeError('service exited '+str(p.returncode))
   time.sleep(.1)
  else:raise RuntimeError('health timeout')
  warm=chat('queue-warm'); print('warmup',warm['status'],flush=True)
  if warm['status']!=200:raise RuntimeError('warmup failed '+str(warm))
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
   a=pool.submit(chat,'queue-active'); wait_for('neurx_active_requests',1)
   b=pool.submit(chat,'queue-wait-one'); wait_for('neurx_queued_requests',1)
   c=pool.submit(chat,'queue-wait-two'); m=wait_for('neurx_queued_requests',2)
   d=pool.submit(chat,'queue-overflow'); overflow=d.result(); q1=b.result(); q2=c.result(); active=a.result()
  after=metrics(); record={'configured_capacity':2,'configured_queue_timeout_ms':2000,'observed_full_metrics':m,'overflow':overflow,'queued':[q1,q2],'active':active,'after':after,'checks':{'overflow_429':overflow['status']==429,'queued_408':q1['status']==408 and q2['status']==408,'active_200':active['status']==200,'queue_drained':after['neurx_queued_requests']==0}}
  save('04_queue_behavior.json',record); print('queue',record['checks'],flush=True)
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   a=pool.submit(chat,'tenant-a-active'); wait_for('neurx_active_requests',1)
   b=pool.submit(chat,'tenant-b-queued','b'); wait_for('neurx_queued_requests',1)
   cross=request('POST','/v1/requests/tenant-b-queued/cancel','a'); own=request('POST','/v1/requests/tenant-b-queued/cancel','b'); cancelled=b.result(); repeated=request('POST','/v1/requests/tenant-b-queued/cancel','b'); done=a.result(); after=metrics()
  checks={'cross_tenant_cancel_404':cross['status']==404,'own_cancel_202':own['status']==202,'queued_request_409':cancelled['status']==409,'repeat_after_cleanup_404':repeated['status']==404,'active_unaffected_200':done['status']==200,'queue_drained':after['neurx_queued_requests']==0}
  save('06_multi_tenant.json',{'cross_cancel':cross,'owner_cancel':own,'cancelled_request':cancelled,'repeated_cancel':repeated,'active_request':done,'metrics_after':after,'checks':checks,'limitations':['Only queued cancellation ownership was tested; no request inspection endpoint was found.','No concurrent completed output-isolation test in this stage.']}); print('tenant',checks,flush=True)
  from cancel_checks import run as cancel_run
  cancellation=cancel_run(port,keys['a'],chat,request,metrics,wait_for); save('05_cancellation.json',cancellation); print('cancellation checks completed',flush=True)
  from sdk_checks import run as sdk_run
  sdk=sdk_run('http://127.0.0.1:'+str(port)+'/v1',keys['a']); save('09_openai_sdk.json',sdk); print('sdk completed',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server exit',p.returncode,flush=True)
