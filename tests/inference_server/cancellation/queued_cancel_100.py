#!/usr/bin/env python3
import json, os, socket, subprocess, time, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r3/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19013'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b';logfile=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/cancel100-server.txt')
def send(ident,n=8,prompt="Count from one to twenty."):
 data=json.dumps({'model':model,'messages':[{'role':'user','content':prompt}],'temperature':0,'max_tokens':n}).encode();s=socket.create_connection(('127.0.0.1',port));s.settimeout(180);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data);return s
def recv(s):
 data=b''
 while True:
  x=s.recv(65536)
  if not x:break
  data+=x
 return data
def metrics():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return dict((k,float(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
def wait(key,value):
 end=time.monotonic()+10
 while metrics()[key]!=value:
  if time.monotonic()>end:raise AssertionError((key,metrics()))
  time.sleep(.01)
with open(logfile,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  warm=send(uuid.uuid4().hex,1,'Reply with digit 4.');warm_result=recv(warm);warm.close();assert warm_result.startswith(b'HTTP/1.1 200'),warm_result
  time.sleep(1); fd_start=len(os.listdir(f'/proc/{p.pid}/fd'));print('fd_start_after_warmup',fd_start,flush=True)
  a=send(uuid.uuid4().hex,64);wait('neurx_active_requests',1)
  for i in range(100):
   ident=uuid.uuid4().hex;b=send(ident);wait('neurx_queued_requests',1)
   request=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
   with urllib.request.urlopen(request,timeout=5) as r: assert r.status==202
   response=recv(b);b.close();assert response.startswith(b'HTTP/1.1 409'),(i,response)
   if (i+1)%10==0:print('cancelled',i+1,flush=True)
  result=recv(a);a.close();assert result.startswith(b'HTTP/1.1 200'),result
  print('active_response',result.decode(),flush=True)
  time.sleep(1);m=metrics();fd_end=len(os.listdir(f'/proc/{p.pid}/fd'));print('metrics',m,'fd_end',fd_end,flush=True)
  assert m['neurx_cancelled_requests_total']==100 and m['neurx_queued_requests']==0 and m['neurx_active_requests']==0
  assert fd_end<=fd_start+2,(fd_start,fd_end)
  print('PASS 100 queued explicit cancellations; active real request completed',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
