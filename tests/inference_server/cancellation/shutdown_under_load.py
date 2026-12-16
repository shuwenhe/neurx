#!/usr/bin/env python3
import json, os, signal, socket, subprocess, time, urllib.request, uuid
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-task2-1-r6/neurx_serve'));port=int(os.environ.get('NEURX_TEST_PORT','19041'));base=f'http://127.0.0.1:{port}';model='neurx-qwen3.6-35b-a3b'
logfile=os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/shutdown-server.txt')
def send(n):
 d=json.dumps({'model':model,'messages':[{'role':'user','content':'Count from one to twenty.'}],'temperature':0,'max_tokens':n}).encode();s=socket.create_connection(('127.0.0.1',port));s.settimeout(180);s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nX-NeurX-Request-Id: '+uuid.uuid4().hex.encode()+b'\r\nContent-Length: '+str(len(d)).encode()+b'\r\n\r\n'+d);return s
def recv(s):
 data=b''
 while True:
  x=s.recv(65536)
  if not x:break
  data+=x
 return data
def metric(key):
 with urllib.request.urlopen(base+'/metrics',timeout=5) as r:return float(dict(line.split() for line in r.read().decode().splitlines())[key])
def wait(key,n):
 end=time.monotonic()+10
 while metric(key)!=n:
  if time.monotonic()>end:raise AssertionError(key)
  time.sleep(.05)
with open(logfile,'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1);print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  a=send(20);wait('neurx_active_requests',1);b=send(1);wait('neurx_queued_requests',1)
  start=time.monotonic();p.send_signal(signal.SIGTERM);rb=recv(b);b.close();print('queued_response',rb.decode(),flush=True);assert rb.startswith(b'HTTP/1.1 503') and b'server_shutdown' in rb
  ra=recv(a);a.close();print('active_response',ra.decode(),flush=True);assert ra.startswith(b'HTTP/1.1 200')
  p.wait(timeout=120);print('server_exit',p.returncode,'seconds',round(time.monotonic()-start,2),flush=True);assert p.returncode==0
  print('PASS shutdown with running and queued real requests',flush=True)
 finally:
  if p.poll() is None:
   p.terminate()
   try:p.wait(timeout=120)
   except subprocess.TimeoutExpired:p.kill();p.wait()
