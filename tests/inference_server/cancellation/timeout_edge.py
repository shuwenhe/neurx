#!/usr/bin/env python3
import json, os, socket, subprocess, time, urllib.error, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r3/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19030'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b'
def send(ident,n):
 d=json.dumps({'model':model,'messages':[{'role':'user','content':'Count from one to twenty.'}],'temperature':0,'max_tokens':n}).encode();s=socket.create_connection(('127.0.0.1',port));s.settimeout(180);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(d)).encode()+b'\r\n\r\n'+d);return s
def recv(s):
 out=b''
 while True:
  d=s.recv(65536)
  if not d:break
  out+=d
 return out
def metric(k):
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return float(dict(line.split() for line in r.read().decode().splitlines())[k])
with open(os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/timeout-edge-server.txt'),'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port),'--queue-timeout-ms','5'],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True);a=send(uuid.uuid4().hex,64)
  end=time.monotonic()+10
  while metric('neurx_active_requests')!=1:
   if time.monotonic()>end:raise AssertionError('no active request')
   time.sleep(.01)
  outcomes={};mismatches=[]
  for i in range(1000):
   ident=uuid.uuid4().hex;b=send(ident,1);time.sleep((3+(i%5)*.5)/1000)
   request=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
   try:
    with urllib.request.urlopen(request,timeout=5) as r: status=r.status; r.read()
   except urllib.error.HTTPError as e:status=e.code;e.read()
   result=recv(b);b.close();response=int(result.split(b' ',2)[1]);outcomes[(status,response)]=outcomes.get((status,response),0)+1
   if (status,response) not in ((202,409),(404,408)):mismatches.append((i,status,response,result.decode()))
   if (i+1)%100==0:print('attempts',i+1,'outcomes',outcomes,'mismatches',len(mismatches),flush=True)
  result=recv(a);a.close();assert result.startswith(b'HTTP/1.1 200'),result
  print('mismatches',mismatches,flush=True);assert not mismatches,'cancel accepted but request reached a different terminal status'
  print('PASS 1000 cancel versus timeout edge races',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
