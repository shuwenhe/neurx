import concurrent.futures, datetime, http.client,json,os,pathlib,secrets,signal,socket,subprocess,time,traceback
P=pathlib.Path(__file__).parent; B='/tmp/neurx-phase4-diag/neurx_serve'; M='/app/shuwen/model/Qwen3.6-35B-A3B';key=secrets.token_hex(32);rid='phase4-repeat-terminal';ctl,child=socket.socketpair();ctl.settimeout(120);s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env.update(NEURX_API_KEY=key,NEURX_TEST_BARRIER_POINT='terminal',NEURX_TEST_BARRIER_ID=rid,NEURX_TEST_BARRIER_FD=str(child.fileno()),CUDA_VISIBLE_DEVICES='0'); cmd=[B,'--model',M,'--port',str(port)];result={'command':cmd,'requested_iterations':100,'status':'PENDING','iterations':[]};start=time.monotonic()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def req(method,path,body=None,request_id=None,timeout=120):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout);h={'Authorization':'Bearer '+key}
 if body is not None:h['Content-Type']='application/json';body=json.dumps(body)
 if request_id:h['X-NeurX-Request-ID']=request_id
 try:c.request(method,path,body,h);r=c.getresponse();return {'status':r.status,'body':r.read().decode(errors='replace')}
 finally:c.close()
def metrics():
 r=req('GET','/metrics'); return {a:b for line in r['body'].splitlines() if len(line.split())==2 for a,b in [line.split()] if a.startswith('neurx_test_') or a in ('neurx_active_requests','neurx_queued_requests','neurx_requests_total','neurx_cancelled_requests_total')}
def save():result['duration_s']=round(time.monotonic()-start,3);(P/'03_terminal_cancel_race.json').write_text(json.dumps(result,indent=2)+'\n')
with (P/'terminal_100_server.log').open('x') as log:
 proc=subprocess.Popen(cmd,env=env,pass_fds=(child.fileno(),),stdout=log,stderr=log);child.close()
 try:
  for _ in range(300):
   try:
    if req('GET','/health',timeout=1)['status']==200:break
   except (OSError,http.client.HTTPException):pass
   if proc.poll() is not None:raise RuntimeError('server exited')
   time.sleep(.1)
  else:raise TimeoutError('health')
  body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':1}
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   for i in range(100):
    row={'iteration':i+1,'start':now()};result['iterations'].append(row)
    try:
     f=pool.submit(req,'POST','/v1/chat/completions',body,rid);assert ctl.recv(1)==b'H';row['barrier_hit']=now();row['at_barrier']=metrics()
     assert row['at_barrier']['neurx_test_registry_entries']=='1' and row['at_barrier']['neurx_active_requests']=='1',row['at_barrier']
     row['cancel']=req('POST','/v1/requests/'+rid+'/cancel');row['cancel_time']=now();assert row['cancel']['status']==202,row['cancel']
     ctl.sendall(b'R');row['released']=now();row['response']=f.result();assert row['response']['status']==409 and json.loads(row['response']['body'])['error']['code']=='request_cancelled',row['response']
     deadline=time.monotonic()+10
     while True:
      row['after']=metrics()
      if row['after']['neurx_test_registry_entries']=='0' and row['after']['neurx_active_requests']=='0':break
      if time.monotonic()>deadline:raise TimeoutError('cleanup')
      time.sleep(.01)
     assert row['after']['neurx_test_model_cache_tokens']=='0' and row['after']['neurx_test_kv_free_failures']=='0',row['after'];row['status']='PASS';row['finished']=now()
    except Exception as e:row['status']='FAIL';row['error']=repr(e);raise
    finally:save()
    if (i+1)%10==0:print('completed',i+1,flush=True)
  result['status']='PASS'
 except Exception as e:result['error']=repr(e);result['traceback']=traceback.format_exc();result['status']='FAIL'
 finally:
  ctl.close();proc.send_signal(signal.SIGTERM)
  try:result['server_exit_code']=proc.wait(timeout=120)
  except subprocess.TimeoutExpired:result['server_exit_code']='timeout';proc.kill();proc.wait()
  save();print('result',result['status'],len(result['iterations']),flush=True)
