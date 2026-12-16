#!/usr/bin/env python3
import json, os, select, socket, subprocess, time, urllib.error, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r4/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19031'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b';logfile=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/invalid-race-server.txt')
def send(ident,data):
 s=socket.create_connection(('127.0.0.1',port));s.settimeout(180);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data);return s
def recv(s):
 out=b''
 while True:
  b=s.recv(65536)
  if not b:break
  out+=b
 return out
def metric():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return float(dict(line.split() for line in r.read().decode().splitlines())['neurx_active_requests'])
with open(logfile,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  warm=json.dumps({'model':model,'messages':[{'role':'user','content':'What is 2 + 2?'}],'temperature':0,'max_tokens':1}).encode();a=send(uuid.uuid4().hex,warm);response=recv(a);a.close();assert response.startswith(b'HTTP/1.1 200')
  invalid=json.dumps({'model':model,'messages':[{'role':'user','content':'x'*990000}],'temperature':0,'max_tokens':-1}).encode();print('invalid_bytes',len(invalid),flush=True);assert len(invalid)<1040000
  outcomes={};bad=[]
  for i in range(100):
   ident=uuid.uuid4().hex;s=send(ident,invalid);deadline=time.monotonic()+1
   while not metric() and not select.select([s],[],[],0)[0] and time.monotonic()<deadline:pass
   req=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
   try:
    with urllib.request.urlopen(req,timeout=5) as r:status=r.status;r.read()
   except urllib.error.HTTPError as e:status=e.code;e.read()
   data=recv(s);s.close();code=int(data.split(b' ',2)[1]);outcomes[(status,code)]=outcomes.get((status,code),0)+1
   if (status,code) not in ((202,409),(404,400)):bad.append((i,status,code))
   if (i+1)%20==0:print('attempts',i+1,'outcomes',outcomes,'mismatch',len(bad),flush=True)
  print('mismatch',bad,flush=True);assert not bad,'accepted cancellation lost to invalid-request response'
  print('PASS cancel versus validation terminal race',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
