#!/usr/bin/env python3
import concurrent.futures, json, os, re, socket, subprocess, threading, time, urllib.error, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r3/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19020'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b'; logname=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/dequeue100-server.txt')
def send(ident,prompt,n):
 d=json.dumps({'model':model,'messages':[{'role':'user','content':prompt}],'temperature':0,'max_tokens':n}).encode();s=socket.create_connection(('127.0.0.1',port),timeout=30);s.settimeout(300);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(d)).encode()+b'\r\n\r\n'+d);return s
def receive(s,initial=b''):
 out=initial
 while True:
  d=s.recv(65536)
  if not d:break
  out+=d
 return out
def metric(k):
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return float(dict(line.split() for line in r.read().decode().splitlines())[k])
def cancel(ident,event):
 event.wait();req=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
 try:
  with urllib.request.urlopen(req,timeout=60) as r: return r.status
 except urllib.error.HTTPError as e:return e.code
with open(logname,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port),'--queue-capacity','128'],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  a=send(uuid.uuid4().hex,'Count from one to twenty.',64);deadline=time.monotonic()+10
  while metric('neurx_active_requests')!=1:
   if time.monotonic()>deadline:raise AssertionError('request A not active')
   time.sleep(.02)
  pairs=[(uuid.uuid4().hex,None) for _ in range(100)]
  pairs=[(ident,send(ident,'Reply with the digit 4.',1)) for ident,_ in pairs]
  deadline=time.monotonic()+20
  while metric('neurx_queued_requests')!=100:
   if time.monotonic()>deadline:raise AssertionError(('not all queued',metric('neurx_queued_requests')))
   time.sleep(.03)
  print('100 requests queued before release',flush=True);event=threading.Event()
  with concurrent.futures.ThreadPoolExecutor(max_workers=100) as pool:
   futures=[pool.submit(cancel,ident,event) for ident,_ in pairs]
   first=a.recv(4096);assert first.startswith(b'HTTP/1.1 200'),first;event.set()
   active=receive(a,first);a.close();print('A completed bytes',len(active),flush=True)
   statuses=[f.result() for f in futures]
  counts={};mismatch=[]
  for i,((ident,s),status) in enumerate(zip(pairs,statuses)):
   response=receive(s);s.close();code=int(response.split(b' ',2)[1]);counts[(status,code)]=counts.get((status,code),0)+1
   if (status,code) not in ((202,409),(404,200)):mismatch.append((i,ident,status,code))
  print('outcomes',counts,'mismatches',mismatch,flush=True);assert not mismatch
  records=re.findall(r'request=\d+ request_id=([0-9a-f]{32}) cancelled reason=explicit',open(logname).read())
  print('complete_cancel_log_records',len(records),flush=True)
  assert len(records)==100 and set(records)=={ident for ident,_ in pairs}, 'missing or interleaved cancellation logs'
  print('PASS 100 cancellations competing at one dequeue boundary',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=180)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
