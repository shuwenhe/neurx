import concurrent.futures,http.client,json,os,pathlib,secrets,signal,socket,subprocess,time,traceback
P=pathlib.Path(__file__).parent; B='/tmp/neurx-phase4-diag/neurx_serve'; M='/app/shuwen/model/Qwen3.6-35B-A3B';results=[]
for point,stream in [('terminal',False),('unregister',False),('before_token',True),('before_done',True),('after_done',True),('worker_acquired',False),('before_acquire',False)]:
 key=secrets.token_hex(32);rid='phase4-'+point; ctl,child=socket.socketpair();ctl.settimeout(180); s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env.update(NEURX_API_KEY=key,NEURX_TEST_BARRIER_POINT=point,NEURX_TEST_BARRIER_ID=rid,NEURX_TEST_BARRIER_FD=str(child.fileno()),CUDA_VISIBLE_DEVICES='0'); cmd=[B,'--model',M,'--port',str(port)]; entry={'point':point,'command':cmd,'status':'PENDING'};start=time.monotonic()
 def req(method,path,body=None,request_id=None,timeout=180):
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout);h={'Authorization':'Bearer '+key}
  if body is not None:h['Content-Type']='application/json';body=json.dumps(body)
  if request_id:h['X-NeurX-Request-ID']=request_id
  try:c.request(method,path,body,h);r=c.getresponse();return {'status':r.status,'body':r.read().decode(errors='replace')}
  finally:c.close()
 with (P/(point+'_server.log')).open('w') as log:
  proc=subprocess.Popen(cmd,env=env,pass_fds=(child.fileno(),),stdout=log,stderr=log);child.close()
  try:
   for _ in range(300):
    try:
     if req('GET','/health',timeout=1)['status']==200:break
    except (OSError,http.client.HTTPException):pass
    if proc.poll() is not None:raise RuntimeError('server exited')
    time.sleep(.1)
   else:raise TimeoutError('health')
   body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':1,'stream':stream}
   with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    future=pool.submit(req,'POST','/v1/chat/completions',body,rid)
    hit=ctl.recv(1);assert hit==b'H',repr(hit);entry['barrier_hit']=True
    if point=='terminal':
     c1=pool.submit(req,'POST','/v1/requests/'+rid+'/cancel');c2=pool.submit(req,'POST','/v1/requests/'+rid+'/cancel');entry['cancellations']=[c1.result(),c2.result()]
    else:entry['cancellations']=[req('POST','/v1/requests/'+rid+'/cancel')]
    ctl.sendall(b'R');entry['response']=future.result()
   for _ in range(100):
    m=req('GET','/metrics');lines=dict(line.split() for line in m['body'].splitlines() if len(line.split())==2)
    if lines.get('neurx_test_registry_entries')=='0' and lines.get('neurx_active_requests')=='0':break
    time.sleep(.05)
   entry['metrics']={k:v for k,v in lines.items() if k.startswith('neurx_test_') or k in ('neurx_active_requests','neurx_queued_requests')}
   statuses=[x['status'] for x in entry['cancellations']];response=entry['response'];post=point in ('unregister','before_done','after_done');expected=404 if post else 202
   assert all(x==expected for x in statuses),(statuses,expected)
   if stream:
    events=[x[6:] for x in response['body'].split('\n\n') if x.startswith('data: ')];entry['events']=events;assert events.count('[DONE]')==1,events
    if post:assert not any('request_cancelled' in x for x in events)
    else:assert any('request_cancelled' in x for x in events)
   else:assert response['status']==(200 if post else 409),response
   assert lines.get('neurx_test_registry_entries')=='0' and lines.get('neurx_active_requests')=='0',entry['metrics'];entry['status']='PASS'
  except Exception as e:entry['status']='FAIL';entry['error']=repr(e);entry['traceback']=traceback.format_exc()
  finally:
   ctl.close();proc.send_signal(signal.SIGTERM)
   try:entry['server_exit_code']=proc.wait(timeout=180)
   except subprocess.TimeoutExpired:entry['server_exit_code']='timeout';proc.kill();proc.wait()
   entry['duration_s']=round(time.monotonic()-start,2);results.append(entry);(P/'controlled_results.json').write_text(json.dumps(results,indent=2)+'\n');print(point,entry['status'],entry.get('error',''),flush=True)
