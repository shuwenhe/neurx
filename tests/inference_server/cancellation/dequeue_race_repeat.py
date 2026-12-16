#!/usr/bin/env python3
"""100 independent races; each A is a real Qwen request holding the scheduler."""
import json, os, socket, subprocess, time, urllib.error, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r4/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19029'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b';logname=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/repeat100-server.txt')
def send(ident):
 d=json.dumps({'model':model,'messages':[{'role':'user','content':'What is 2 + 2?'}],'temperature':0,'max_tokens':1}).encode();s=socket.create_connection(('127.0.0.1',port),timeout=30);s.settimeout(300);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(d)).encode()+b'\r\n\r\n'+d);return s
def recv(s,first=b''):
 out=first
 while True:
  d=s.recv(65536)
  if not d:break
  out+=d
 return out
def metric(k):
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return float(dict(line.split() for line in r.read().decode().splitlines())[k])
def wait(k,n,seconds=30):
 end=time.monotonic()+seconds
 while metric(k)!=n:
  if time.monotonic()>end:raise AssertionError((k,metric(k),n))
  time.sleep(.01)
with open(logname,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  warm=send(uuid.uuid4().hex);w=recv(warm);warm.close();assert w.startswith(b'HTTP/1.1 200'),w
  time.sleep(1);fd_start=len(os.listdir(f'/proc/{p.pid}/fd'));print('warmup_complete fd',fd_start,flush=True)
  outcomes={};started=time.monotonic()
  for i in range(100):
   a=send(uuid.uuid4().hex);wait('neurx_active_requests',1); ident=uuid.uuid4().hex;b=send(ident);wait('neurx_queued_requests',1)
   first=a.recv(4096);assert first.startswith(b'HTTP/1.1 200'),first
   request=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
   try:
    with urllib.request.urlopen(request,timeout=10) as r:status=r.status;r.read()
   except urllib.error.HTTPError as e:status=e.code;e.read()
   result=recv(b);b.close();rest=recv(a,first);a.close();code=int(result.split(b' ',2)[1]);outcomes[(status,code)]=outcomes.get((status,code),0)+1
   if (status,code) not in ((202,409),(404,200)):raise AssertionError((i,status,code,result))
   if (i+1)%5==0:
    print('rounds',i+1,'elapsed_s',round(time.monotonic()-started,1),'outcomes',outcomes,'fd',len(os.listdir(f'/proc/{p.pid}/fd')),flush=True)
  time.sleep(1);fd_end=len(os.listdir(f'/proc/{p.pid}/fd'));print('fd_start',fd_start,'fd_end',fd_end,'outcomes',outcomes,flush=True)
  assert fd_end<=fd_start+2,(fd_start,fd_end)
  print('PASS 100 independent dequeue boundary races',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=180)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
