import concurrent.futures, datetime, hashlib, http.client, json, os, pathlib, secrets, socket, statistics, subprocess, threading, time
P=pathlib.Path(__file__).parent
B='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve'; M='/app/shuwen/model/Qwen3.6-35B-A3B'
key=secrets.token_hex(32); env=os.environ.copy(); env.pop('NEURX_API_KEYS',None); env['NEURX_API_KEY']=key; env['CUDA_VISIBLE_DEVICES']='0'
s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close()
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def req(i,prompt,prefix='c',max_tokens=10):
    rid=f'{prefix}-{i:03d}'; start=time.monotonic(); submitted=now(); status=None; body=''; error=None; text=None
    try:
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=600)
        c.request('POST','/v1/chat/completions',json.dumps({'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':prompt}], 'temperature':0.0,'max_tokens':max_tokens}),{'Authorization':'Bearer '+key,'Content-Type':'application/json','X-NeurX-Request-ID':rid})
        r=c.getresponse(); status=r.status; body=r.read().decode('utf-8',errors='replace'); c.close()
        if status==200:
            obj=json.loads(body); text=obj['choices'][0]['message']['content']; assert isinstance(text,str) and text.strip(), 'empty model output'
        else: error='HTTP '+str(status)
    except Exception as e: error=f'{type(e).__name__}: {e}'
    return {'client_id':i,'request_id':rid,'prompt':prompt,'submitted_utc':submitted,'completed_utc':now(),'latency_s':time.monotonic()-start,'status':status,'response_body':body,'generated_text':text,'error':error,'queue_wait_s':None,'ttft_s':None}
def save(name,obj):
    with (P/name).open('x') as f: json.dump(obj,f,indent=2)
def health():
    try:
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=1); c.request('GET','/health',headers={'Authorization':'Bearer '+key}); r=c.getresponse(); r.read(); c.close(); return r.status==200
    except OSError:return False
info={'timestamp_utc':now(),'git_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd='/app/shuwen/neurx',text=True).strip(),'binary_sha256':hashlib.sha256(open(B,'rb').read()).hexdigest(),'model':M,'command':[B,'--model',M,'--port',str(port)],'gpu':subprocess.run(['nvidia-smi','--query-gpu=name,driver_version,memory.total,memory.used','--format=csv,noheader'],capture_output=True,text=True).stdout,'temperature':0.0,'queue_capacity_default':32,'queue_timeout_ms_default':600000}
save('00_environment.json',info)
with (P/'service_stdout.log').open('x') as out,(P/'service_stderr.log').open('x') as err:
 p=subprocess.Popen([B,'--model',M,'--port',str(port)],env=env,stdout=out,stderr=err)
 try:
  for _ in range(600):
   if health():break
   if p.poll() is not None: raise RuntimeError('server exited '+str(p.returncode))
   time.sleep(.1)
  else: raise RuntimeError('health timeout')
  warm=req(0,'Reply with the number 2.','warm',5); save('warmup.json',warm); print('warmup',warm['status'],repr(warm['generated_text']),warm['error'],flush=True)
  if warm['error']: raise RuntimeError('warmup failed')
  prompts=['What is 2 + 3? Answer with the number only.','What is 7 + 4? Answer with the number only.','What is 9 - 3? Answer with the number only.','What is 3 * 4? Answer with the number only.','What is 15 - 7? Answer with the number only.','What is 6 + 7? Answer with the number only.','What is 5 * 3? Answer with the number only.','What is 18 / 3? Answer with the number only.','What is 20 - 9? Answer with the number only.','What is 8 + 6? Answer with the number only.']
  barrier=threading.Barrier(10)
  def client(i): barrier.wait(); return req(i+1,prompts[i])
  t=time.monotonic()
  with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex: results=list(ex.map(client,range(10)))
  elapsed=time.monotonic()-t; valid=sum(not r['error'] for r in results); vals=sorted(r['latency_s'] for r in results)
  save('02_concurrent_10_clients.json',{'requests':results,'success_nonempty':valid,'http_429':sum(r['status']==429 for r in results),'errors':sum(bool(r['error']) for r in results),'elapsed_s':elapsed,'throughput_requests_per_s':valid/elapsed,'mean_s':statistics.mean(vals),'median_s':statistics.median(vals),'p95_nearest_rank_s':vals[9],'max_s':max(vals),'server_alive':p.poll() is None,'semantic_correctness':'PENDING manual evaluation','queue_attribution':'PENDING: log has server request numbers but not client IDs'})
  print('concurrent',valid,'/10', 'errors', [r['error'] for r in results],flush=True)
  if valid!=10: print('concurrency nonempty validation failed; stopping per staged acceptance',flush=True)
  else:
   seq=[]
   for i in range(1,101):
    seq.append(req(i,'Count to 2. Answer concisely.','seq',10))
    if i%10==0: print('sequential',i,'errors',sum(bool(x['error']) for x in seq),flush=True)
   save('01_corrected_sequential_test.json',{'requests':seq,'success_nonempty':sum(not r['error'] for r in seq),'errors':sum(bool(r['error']) for r in seq),'server_alive':p.poll() is None,'semantic_correctness':'PENDING manual evaluation'})
 finally:
  p.terminate()
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill(); p.wait()
  print('server exit',p.returncode,flush=True)
