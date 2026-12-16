#!/usr/bin/env python3
import json, os, socket, subprocess, time, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r3/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19008'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b';logfile=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/running-explicit-server.txt')
def body(text,n):return json.dumps({'model':model,'messages':[{'role':'user','content':text}],'temperature':0,'max_tokens':n}).encode()
def chat():
 req=urllib.request.Request(base+'/v1/chat/completions',body('Reply with digit 4.',1),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=180) as r: print('recovery',r.status,json.load(r)['choices'][0]['message']['content'],flush=True)
def metrics():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return dict((k,float(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
with open(logfile,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1); print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True); chat()
  ident=uuid.uuid4().hex; data=body('Count from 1 to 100.',64);s=socket.create_connection(('127.0.0.1',port));s.settimeout(180)
  s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data)
  end=time.monotonic()+10
  while not metrics()['neurx_active_requests']:
   if time.monotonic()>end: raise AssertionError('request not active')
   time.sleep(.05)
  time.sleep(1);start=time.monotonic()
  req=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
  with urllib.request.urlopen(req,timeout=10) as r:print('cancel',r.status,r.read().decode(),flush=True);assert r.status==202
  response=b''
  while True:
   chunk=s.recv(65536)
   if not chunk:break
   response+=chunk
  s.close();print('response_seconds',round(time.monotonic()-start,2),response.decode(),flush=True);assert response.startswith(b'HTTP/1.1 409')
  chat();print('PASS explicit running cancellation and recovery',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
