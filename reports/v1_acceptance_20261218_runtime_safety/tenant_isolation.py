import concurrent.futures,datetime,http.client,json,os,pathlib,secrets,socket,subprocess,threading,time
P=pathlib.Path(__file__).parent;B='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve';M='/app/shuwen/model/Qwen3.6-35B-A3B';keys={'A':secrets.token_hex(32),'B':secrets.token_hex(32)};env=os.environ.copy();env.pop('NEURX_API_KEY',None);env['NEURX_API_KEYS']=json.dumps({'tenant-a':keys['A'],'tenant-b':keys['B']});env['CUDA_VISIBLE_DEVICES']='0'
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
def req(method,path,tenant='A',body=None,rid=None):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=300);h={'Authorization':'Bearer '+keys[tenant]}
 if body is not None:h['Content-Type']='application/json';body=json.dumps(body)
 if rid:h['X-NeurX-Request-ID']=rid
 start=time.monotonic(); t=datetime.datetime.now(datetime.timezone.utc).isoformat()
 try:c.request(method,path,body,h);r=c.getresponse();return {'status':r.status,'body':r.read().decode(errors='replace'),'submitted_utc':t,'elapsed_s':time.monotonic()-start}
 except Exception as e:return {'error':type(e).__name__+': '+str(e),'elapsed_s':time.monotonic()-start}
 finally:c.close()
def chat(tenant,rid,num):
 result=req('POST','/v1/chat/completions',tenant,{'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':f'What is {num-2} + 2? Answer with the number only.'}],'temperature':0,'max_tokens':5},rid);result.update({'tenant':tenant,'request_id':rid,'expected':str(num)})
 try:result['output']=json.loads(result['body'])['choices'][0]['message']['content'].strip()
 except (ValueError,KeyError,IndexError,TypeError):result['output']=None
 return result
def metrics():return {k:float(v) for k,v in (line.split() for line in req('GET','/metrics')['body'].splitlines())}
def wait(k,n):
 end=time.monotonic()+30
 while time.monotonic()<end:
  m=metrics()
  if m[k]==n:return m
  time.sleep(.05)
 raise TimeoutError(f'{k} != {n}; {m}')
with (P/'tenant_server_stdout.log').open('x') as out,(P/'tenant_server_stderr.log').open('x') as err:
 p=subprocess.Popen([B,'--model',M,'--port',str(port)],env=env,stdout=out,stderr=err);result={'command':[B,'--model',M,'--port',str(port)]}
 try:
  for i in range(600):
   if req('GET','/health').get('status')==200:break
   if p.poll() is not None:raise RuntimeError('server exited')
   time.sleep(.1)
  else:raise TimeoutError('health')
  warm=chat('A','warmup',5);result['warmup']=warm
  if warm['status']!=200:raise RuntimeError('warmup failed')
  cases=[('A','shared-1',7),('B','shared-1',11),('A','shared-2',13),('B','shared-2',17)];barrier=threading.Barrier(4)
  def worker(c):barrier.wait();return chat(*c)
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: rows=list(pool.map(worker,cases))
  result['concurrent']=rows;result['concurrent_correct']=all(x.get('status')==200 and x['output']==x['expected'] for x in rows)
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   active=pool.submit(chat,'A','a-active',19);wait('neurx_active_requests',1)
   queued=pool.submit(chat,'B','b-queued',23);wait('neurx_queued_requests',1)
   result['inspect_cross']=req('GET','/v1/requests/b-queued','A');result['inspect_own']=req('GET','/v1/requests/b-queued','B')
   result['cross_cancel']=req('POST','/v1/requests/b-queued/cancel','A');result['owner_b_cancel']=req('POST','/v1/requests/b-queued/cancel','B');result['owner_a_cancel']=req('POST','/v1/requests/a-active/cancel','A');result['queued_response']=queued.result();result['active_response']=active.result()
  result['metrics_after']=metrics();result['server_alive']=p.poll() is None;result['limitations']=['No request-inspection route or HTTP session identifiers were found; 404 on both own and cross GET proves no accessible route, not fine-grained inspection authorization.','Shared-ID test exercises independent active request registrations, not persistent sessions.']
 except Exception as e:result['exception']=type(e).__name__+': '+str(e)
 finally:
  p.terminate()
  try:p.wait(timeout=15)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  result['exit_code']=p.returncode
  with (P/'05_concurrent_tenant_isolation.json').open('x') as f:json.dump(result,f,indent=2)
  print('tenant concurrent',result.get('concurrent_correct'),'error',result.get('exception'),flush=True)
