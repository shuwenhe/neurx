#!/usr/bin/env python3
import json, os, socket, struct, subprocess, time, urllib.request
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-acceptance-20261216/neurx_serve'))
port=int(os.environ.get('NEURX_TEST_PORT','18992')); base=f'http://127.0.0.1:{port}'; model='neurx-qwen3.6-35b-a3b'
def body(prompt, count): return json.dumps({'model':model,'messages':[{'role':'user','content':prompt}],'temperature':0,'max_tokens':count}).encode()
def metrics():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r: return dict((k,float(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
def chat():
 req=urllib.request.Request(base+'/v1/chat/completions',body('Reply with the digit 4.',1),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=180) as r: print('http',r.status,r.read().decode(),flush=True)
with open(os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/running-rst-server.txt'),'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1); print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True); chat()
  data=body('Count from 1 to 100 in order.',64)
  s=socket.create_connection(('127.0.0.1',port)); s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data)
  deadline=time.monotonic()+10
  while metrics()['neurx_active_requests'] != 1:
   if time.monotonic()>deadline: raise RuntimeError('not running')
   time.sleep(.05)
  time.sleep(1); s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0)); s.close(); start=time.monotonic()
  while metrics()['neurx_active_requests'] and time.monotonic()-start < 30: time.sleep(.2)
  active=metrics()['neurx_active_requests']; print('active_after_reset',active,'seconds',round(time.monotonic()-start,2),flush=True)
  if active: raise AssertionError('running request not cancelled within 30 seconds')
  chat(); print('PASS running RST and recovery',flush=True)
 finally:
  p.terminate()
  try: p.wait(timeout=180)
  except subprocess.TimeoutExpired: p.kill(); p.wait()
  print('server_exit',p.returncode,flush=True)
