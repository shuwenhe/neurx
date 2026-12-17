import http.client,json,os,pathlib,secrets,socket,struct,subprocess,time,threading,concurrent.futures
P=pathlib.Path(__file__).parent;B='/app/shuwen/neurx/artifact/build/serving_native/neurx_serve';M='/app/shuwen/model/Qwen3.6-35B-A3B';key=secrets.token_hex(32);s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key
body=json.dumps({'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Count from 1 to 20, separated by commas.'}],'max_tokens':40,'temperature':0,'stream':True}).encode()
def send(rid):
 s=socket.create_connection(('127.0.0.1',port));s.settimeout(180);h=f'POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {key}\r\nContent-Type: application/json\r\nX-NeurX-Request-ID: {rid}\r\nContent-Length: {len(body)}\r\n\r\n'.encode();s.sendall(h+body);return s
def metrics():
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=5);c.request('GET','/metrics',headers={'Authorization':'Bearer '+key});r=c.getresponse();data=r.read().decode();c.close();return {k:float(v) for k,v in (x.split() for x in data.splitlines())}
def wait(k,n,t=30):
 deadline=time.monotonic()+t
 while time.monotonic()<deadline:
  m=metrics()
  if m[k]==n:return m
  time.sleep(.05)
 raise RuntimeError('wait '+k+' '+str(n)+' '+str(m))
def reset(s):s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0));s.close()
result={'status':'PARTIAL'}
with (P/'disconnect_server_stdout.log').open('x') as out,(P/'disconnect_server_stderr.log').open('x') as err:
 p=subprocess.Popen([B,'--model',M,'--port',str(port)],env=env,stdout=out,stderr=err)
 try:
  for _ in range(600):
   try:metrics();break
   except OSError:
    if p.poll() is not None:raise RuntimeError('server exited');
    time.sleep(.1)
  else:raise RuntimeError('readiness timeout')
  a=send('disconnect-active');wait('neurx_active_requests',1)
  b=send('disconnect-queued');wait('neurx_queued_requests',1);reset(b);result['queue_drained_after_reset']=wait('neurx_queued_requests',0)
  data=b''
  while b'"content"' not in data:
   x=a.recv(4096)
   if not x:break
   data+=x
  result['active_received_content_before_reset']=b'"content"' in data;reset(a);result['active_drained_after_reset']=wait('neurx_active_requests',0,60)
  recovery=send('disconnect-recovery');response=b''
  while True:
   x=recovery.recv(65536)
   if not x:break
   response+=x
  recovery.close();result['recovery_response']=response.decode(errors='replace');result['recovery_http_200']=response.startswith(b'HTTP/1.1 200')
  races=[]
  for i in range(5):
   rid='completion-race-'+str(i); seen=threading.Event()
   def race_client():
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=180);payload={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Reply with 5.'}],'temperature':0,'max_tokens':1,'stream':True};record={'lines':[]}
    try:
     conn.request('POST','/v1/chat/completions',json.dumps(payload),{'Authorization':'Bearer '+key,'Content-Type':'application/json','X-NeurX-Request-ID':rid});r=conn.getresponse();record['status']=r.status
     while True:
      line=r.readline()
      if not line:break
      v=line.decode(errors='replace').strip()
      if v:record['lines'].append(v)
      if '\"content\"' in v:seen.set()
      if v=='data: [DONE]':break
    except Exception as e:record['error']=type(e).__name__+': '+str(e)
    finally:conn.close()
    return record
   with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
    f=pool.submit(race_client)
    if seen.wait(180):
     c=http.client.HTTPConnection('127.0.0.1',port,timeout=10);c.request('POST','/v1/requests/'+rid+'/cancel',headers={'Authorization':'Bearer '+key});r=c.getresponse();cancel={'status':r.status,'body':r.read().decode()};c.close()
    else:cancel={'error':'no first content within timeout'}
    races.append({'request_id':rid,'cancel':cancel,'stream':f.result()})
  result['completion_races']=races;result['metrics_after']=metrics();result['server_alive']=p.poll() is None
 except Exception as e:result['error']=type(e).__name__+': '+str(e)
 finally:
  p.terminate()
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  result['exit_code']=p.returncode
  with (P/'05_disconnect.json').open('x') as f:json.dump(result,f,indent=2)
  print('disconnect result',result.get('error','completed'),flush=True)
