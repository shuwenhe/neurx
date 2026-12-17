import http.client,os,pathlib,secrets,socket,subprocess,sys,time
P=pathlib.Path(__file__).parent;binary=sys.argv[1];s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();key=secrets.token_hex(32);env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key
with (P/'kv_release_smoke.log').open('x') as f:
 p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--port',str(port)],env=env,stdout=f,stderr=f)
 try:
  for _ in range(100):
   try:
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET','/metrics',headers={'Authorization':'Bearer '+key});r=c.getresponse();body=r.read().decode();c.close()
    if r.status==200:break
   except OSError:time.sleep(.1)
  else:raise RuntimeError('service not ready')
  m=dict(line.split() for line in body.splitlines());assert all(m.get(k)=='0' for k in ['neurx_test_registry_entries','neurx_test_kv_live_bytes','neurx_test_kv_live_allocations','neurx_test_kv_free_failures']),m
 finally:
  p.terminate()
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill();p.wait()
 f.flush()
text=(P/'kv_release_smoke.log').read_text();assert 'test_kv_final_bytes=0 test_kv_final_allocations=0 test_kv_free_failures=0' in text,text
print('PASS idle registry, KV counters and shutdown report')
