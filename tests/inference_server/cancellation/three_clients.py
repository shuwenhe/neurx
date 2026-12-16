#!/usr/bin/env python3
import json, os, socket, struct, subprocess, threading, time, urllib.request
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r2/neurx_serve')); port=int(os.environ.get('NEURX_TEST_PORT','18999')); base=f'http://127.0.0.1:{port}'; model='neurx-qwen3.6-35b-a3b'
logpath=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/three-server.txt')
def payload(prompt): return json.dumps({'model':model,'messages':[{'role':'user','content':prompt}],'temperature':0,'max_tokens':8}).encode()
def req(prompt):
 body=payload(prompt); s=socket.create_connection(('127.0.0.1',port)); s.settimeout(180); s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body); return s
def metrics():
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return dict((k,float(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
def wait_for(key,val):
 end=time.monotonic()+15
 while metrics()[key]!=val:
  if time.monotonic()>end:raise AssertionError((key,metrics()))
  time.sleep(.05)
def receive(s):
 b=b''
 while True:
  x=s.recv(65536)
  if not x: break
  b+=x
 assert b.startswith(b'HTTP/1.1 200 OK'),b
 j=json.loads(b.split(b'\r\n\r\n',1)[1]); return j['choices'][0]['message']['content']
with open(logpath,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1); print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  a=req('What is 1 + 2? Answer briefly.'); wait_for('neurx_active_requests',1)
  b=req('What is 2 + 2? Answer briefly.'); wait_for('neurx_queued_requests',1)
  c=req('What is 3 + 2? Answer briefly.'); c.shutdown(socket.SHUT_WR); wait_for('neurx_queued_requests',2)
  b.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0)); b.close(); wait_for('neurx_queued_requests',1); print('B reset removed, C still queued after half-close',flush=True)
  answer_a=receive(a); a.close(); answer_c=receive(c); c.close(); print('A',answer_a,'C',answer_c,flush=True)
  assert '3' in answer_a and '5' in answer_c
  print('PASS A and C after B RST',flush=True)
 finally:
  p.terminate()
  try:p.wait(timeout=120)
  except subprocess.TimeoutExpired:p.kill();p.wait()
  print('server_exit',p.returncode,flush=True)
