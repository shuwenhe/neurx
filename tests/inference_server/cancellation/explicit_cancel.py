#!/usr/bin/env python3
import json, os, socket, subprocess, time, urllib.error, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r2/neurx_serve')); port=int(os.environ.get('NEURX_TEST_PORT','19007')); base=f'http://127.0.0.1:{port}'; model='neurx-qwen3.6-35b-a3b'
logfile=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/explicit-before-server.txt')
def payload(text,n):return json.dumps({'model':model,'messages':[{'role':'user','content':text}],'temperature':0,'max_tokens':n}).encode()
def send(prompt, n, request_id):
 b=payload(prompt,n); s=socket.create_connection(('127.0.0.1',port));s.settimeout(180)
 s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+request_id.encode()+b'\r\nContent-Length: '+str(len(b)).encode()+b'\r\n\r\n'+b);return s
def recv(s):
 data=b''
 while True:
  chunk=s.recv(65536)
  if not chunk:break
  data+=chunk
 return data
def metrics():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return dict((k,float(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
def wait(k,n):
 end=time.monotonic()+15
 while metrics()[k]!=n:
  if time.monotonic()>end:raise AssertionError((k,metrics()))
  time.sleep(.05)
with open(logfile,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  a=send('What is 1 + 2? Answer briefly.',8,uuid.uuid4().hex);wait('neurx_active_requests',1)
  ident=uuid.uuid4().hex;b=send('What is 2 + 2? Answer briefly.',8,ident);wait('neurx_queued_requests',1)
  req=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
  try:
   with urllib.request.urlopen(req,timeout=10) as r: status=r.status; answer=r.read().decode()
  except urllib.error.HTTPError as e:status=e.code;answer=e.read().decode()
  print('cancel_response',status,answer,flush=True)
  assert status==202,'explicit cancellation not accepted'
  wait('neurx_queued_requests',0)
  rb=recv(b);b.close();print('cancelled_response',rb.decode(),flush=True);assert rb.startswith(b'HTTP/1.1 409')
  ra=recv(a);a.close();print('active_response',ra.decode(),flush=True);assert ra.startswith(b'HTTP/1.1 200') and '3' in ra.decode()
  print('PASS explicit queued cancellation with real model',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
