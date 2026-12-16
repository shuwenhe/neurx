import json, os, socket, subprocess, time
binary=os.path.realpath(os.environ.get('NEURX_SERVER_BINARY','/tmp/neurx-v1-acceptance-20261216/neurx_serve')); port=int(os.environ.get('NEURX_TEST_PORT','18993'))
body=json.dumps({'model':'neurx-qwen3.6-35b-a3b','messages':[{'role':'user','content':'What is 2 + 2?'}],'temperature':0,'max_tokens':8}).encode()
with open(os.environ.get('NEURX_TEST_SERVER_LOG','reports/v1_acceptance_20261216_task2_1/halfclose-server.txt'),'w') as log:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name','neurx-qwen3.6-35b-a3b','--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
 try:
  time.sleep(1); print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
  with socket.create_connection(('127.0.0.1',port),timeout=10) as s:
   s.settimeout(180); s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body); s.shutdown(socket.SHUT_WR)
   data=b''
   while True:
    chunk=s.recv(65536)
    if not chunk: break
    data+=chunk
  print(data.decode(),flush=True)
  assert data.startswith(b'HTTP/1.1 200 OK') and json.loads(data.split(b'\r\n\r\n',1)[1])['choices'][0]['message']['content']
  print('PASS half-closed client received real-model response',flush=True)
 finally:
  p.terminate()
  try: p.wait(timeout=60)
  except subprocess.TimeoutExpired: p.kill(); p.wait()
  print('server_exit',p.returncode,flush=True)
