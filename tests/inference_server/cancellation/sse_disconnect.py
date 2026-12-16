#!/usr/bin/env python3
import json, os, socket, subprocess, time, urllib.request
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r2/neurx_serve')); port=int(os.environ.get('NEURX_TEST_PORT','18998')); model='neurx-qwen3.6-35b-a3b'; base=f'http://127.0.0.1:{port}'
log_path=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/sse-before-server.txt')
def payload(prompt,count,stream): return json.dumps({'model':model,'messages':[{'role':'user','content':prompt}],'temperature':0,'max_tokens':count,'stream':stream}).encode()
def active():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r: return int(dict(line.split() for line in r.read().decode().splitlines())['neurx_active_requests'])
with open(log_path,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1); print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  data=payload('Count from 1 to 100.',64,True)
  with socket.create_connection(('127.0.0.1',port),timeout=10) as s:
   s.settimeout(180); s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data)
   buf=b''
   while b'"content"' not in buf: buf+=s.recv(4096)
   print('first_content_received',flush=True)
  started=time.monotonic()
  while active() and time.monotonic()-started<40: time.sleep(.2)
  assert not active(), 'stream request did not stop'
  print('active_stopped_seconds',round(time.monotonic()-started,2),flush=True)
  req=urllib.request.Request(base+'/v1/chat/completions',payload('Reply with the digit 4.',1,False),{'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=180) as r:
   result=json.load(r); print('recovery',r.status,result['choices'][0]['message']['content'],flush=True)
  logs=open(log_path).read(); print('cancel_logged', 'cancelled' in logs,flush=True)
  assert 'cancelled' in logs, 'stream disconnect not recorded as cancellation'
  print('PASS SSE disconnect and recovery',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=90)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
