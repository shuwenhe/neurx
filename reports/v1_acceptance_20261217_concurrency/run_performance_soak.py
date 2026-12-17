import concurrent.futures, datetime, http.client, json, os, pathlib, secrets, socket, statistics, subprocess, threading, time
P=pathlib.Path(__file__).parent; B='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve'; M='/app/shuwen/model/Qwen3.6-35B-A3B'; key=secrets.token_hex(32)
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key;env['CUDA_VISIBLE_DEVICES']='0'
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def request(rid,stream=True):
 start=time.monotonic(); result={'id':rid,'submitted_utc':utc(),'chunks':[],'status':None,'error':None};c=http.client.HTTPConnection('127.0.0.1',port,timeout=600)
 body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Count from 1 to 5, separated by commas. Answer with the numbers only.'}],'temperature':0,'max_tokens':10,'stream':stream}
 try:
  c.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+key,'Content-Type':'application/json','X-NeurX-Request-ID':rid});r=c.getresponse();result['status']=r.status
  if r.status==200 and stream:
   while True:
    line=r.readline()
    if not line:break
    if line.startswith(b'data: '):
     data=line[6:].strip()
     if data==b'[DONE]':result['done']=True;break
     obj=json.loads(data); t=time.monotonic()-start;result['chunks'].append({'seconds':t,'data':obj})
   contents=[(x['seconds'],x['data']['choices'][0].get('delta',{}).get('content','')) for x in result['chunks']];contents=[(t,v) for t,v in contents if v];result['generated_text']=''.join(v for _,v in contents);result['output_tokens_from_content_chunks']=len(contents);result['ttft_s']=contents[0][0] if contents else None;result['tpot_s']=(contents[-1][0]-contents[0][0])/(len(contents)-1) if len(contents)>1 else None
   if not result.get('done') or not result['generated_text'].strip():result['error']='missing DONE or empty output'
  else:
   result['body']=r.read().decode(errors='replace')
   if r.status!=200:result['error']='HTTP '+str(r.status)
   elif not stream:
    data=json.loads(result['body']);result['generated_text']=data['choices'][0]['message']['content'];result['usage']=data.get('usage');result['error']=None if result['generated_text'].strip() else 'empty output'
 except Exception as e:result['error']=type(e).__name__+': '+str(e)
 finally:c.close()
 result['completed_utc']=utc();result['latency_s']=time.monotonic()-start;return result
def query(path):
 try:
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=3);c.request('GET',path,headers={'Authorization':'Bearer '+key});r=c.getresponse();b=r.read().decode();c.close();return {'status':r.status,'body':b}
 except Exception as e:return {'error':type(e).__name__}
def save(name,obj):
 with (P/name).open('x') as f:json.dump(obj,f,indent=2)
samples=[];stop=threading.Event()
def sample():
 while not stop.is_set():
  gpu=subprocess.run(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True)
  rss=subprocess.run(['ps','-o','rss=','-p',str(p.pid)],capture_output=True,text=True)
  samples.append({'utc':utc(),'monotonic':time.monotonic(),'gpu':gpu.stdout.strip(),'rss_kib':rss.stdout.strip(),'metrics':query('/metrics')});stop.wait(15)
with (P/'perf_service_stdout.log').open('x') as out,(P/'perf_service_stderr.log').open('x') as err:
 p=subprocess.Popen([B,'--model',M,'--port',str(port)],env=env,stdout=out,stderr=err);thread=None
 try:
  for _ in range(600):
   if query('/health').get('status')==200:break
   if p.poll() is not None:raise RuntimeError('server exited')
   time.sleep(.1)
  else:raise RuntimeError('health timeout')
  warm=request('perf-warm',False);save('performance_warmup.json',warm)
  if warm['error']:raise RuntimeError('warmup failure')
  from sdk_checks import run as sdk_run
  sdk=sdk_run('http://127.0.0.1:'+str(port)+'/v1',key);save('09_openai_sdk_default_queue.json',sdk);print('default queue SDK checks completed',flush=True)
  thread=threading.Thread(target=sample);thread.start()
  baseline=[]
  for n in [1,2,4,8,10]:
   barrier=threading.Barrier(n)
   def client(i):barrier.wait();return request(f'perf-{n}-{i}')
   t=time.monotonic()
   with concurrent.futures.ThreadPoolExecutor(max_workers=n) as pool:rows=list(pool.map(client,range(n)))
   elapsed=time.monotonic()-t;good=[r for r in rows if not r['error']];lat=sorted(r['latency_s'] for r in rows)
   baseline.append({'concurrency':n,'elapsed_s':elapsed,'requests':rows,'success':len(good),'request_throughput':len(good)/elapsed,'latency_mean_s':statistics.mean(lat),'latency_p50_s':statistics.median(lat),'latency_p95_nearest_rank_s':lat[max(0,__import__('math').ceil(.95*n)-1)],'latency_p99_nearest_rank_s':lat[max(0,__import__('math').ceil(.99*n)-1)]});print('performance',n,'success',len(good),flush=True)
  save('10_performance_baseline.json',{'workload':'identical deterministic counting prompt, streaming, max_tokens 10','warmup':warm,'results':baseline,'measurement_notes':'TTFT measured to first content chunk, TPOT from content chunks when >1 token; peak GPU memory from separately sampled telemetry, not continuous peak. Prompt tokens from warmup usage.'})
  start=time.monotonic();rows=[];print('soak start',utc(),flush=True)
  while time.monotonic()-start<1800 and p.poll() is None:
   r=request(f'soak-{len(rows):04d}',False);rows.append(r)
   if len(rows)%20==0:print('soak',len(rows),'elapsed',round(time.monotonic()-start),'errors',sum(bool(x['error']) for x in rows),flush=True)
  save('07_soak_test.json',{'start_monotonic':start,'elapsed_s':time.monotonic()-start,'requests':rows,'errors':sum(bool(r['error']) for r in rows),'server_alive':p.poll() is None,'monitoring_interval_s':15,'limitations':['KV-cache allocations and registry size are not exported by existing metrics; direct leak verification requires additional instrumentation.']})
 finally:
  stop.set()
  if thread:thread.join(timeout=10)
  save('performance_soak_samples.json',samples)
  p.terminate()
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server exit',p.returncode,flush=True)
