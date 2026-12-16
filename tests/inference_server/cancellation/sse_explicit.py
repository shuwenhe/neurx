#!/usr/bin/env python3
import json, os, socket, subprocess, time, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r3/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19014'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b';logfile=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/sse-explicit-server.txt')
with open(logfile,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  ident=uuid.uuid4().hex;data=json.dumps({'model':model,'messages':[{'role':'user','content':'Count from 1 to 100.'}],'temperature':0,'max_tokens':64,'stream':True}).encode()
  with socket.create_connection(('127.0.0.1',port)) as s:
   s.settimeout(180);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+ident.encode()+b'\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data)
   buf=b''
   while b'"content"' not in buf:buf+=s.recv(4096)
   print('first_token_received',flush=True)
   req=urllib.request.Request(base+'/v1/requests/'+ident+'/cancel',data=b'',method='POST')
   with urllib.request.urlopen(req,timeout=10) as r:print('cancel',r.status,r.read().decode(),flush=True);assert r.status==202
   while True:
    part=s.recv(65536)
    if not part:break
    buf+=part
  print('sse',buf.decode(),flush=True)
  assert b'"request_cancelled"' in buf and b'data: [DONE]' in buf
  print('PASS explicit SSE cancellation',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
