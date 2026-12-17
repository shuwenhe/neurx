import http.client,os,secrets,socket,subprocess,sys,time
binary=sys.argv[1];s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();key=secrets.token_hex(32);env=os.environ.copy();env.pop('NEURX_API_KEYS',None);env['NEURX_API_KEY']=key
p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
 for _ in range(100):
  try:
   c=http.client.HTTPConnection('127.0.0.1',port,timeout=1);c.request('GET','/metrics',headers={'Authorization':'Bearer '+key});r=c.getresponse();body=r.read().decode();c.close()
   if r.status==200:break
  except OSError:time.sleep(.1)
 else:raise RuntimeError('service not ready')
 metrics=dict(line.split() for line in body.splitlines());assert metrics.get('neurx_test_registry_entries')=='0', 'missing or nonzero test-only registry metric';assert metrics.get('neurx_test_model_cache_tokens')=='-1','missing pre-load cache token metric';assert metrics.get('neurx_test_kv_live_bytes')=='0','missing or nonzero direct KV allocation metric';assert metrics.get('neurx_test_kv_live_allocations')=='0','missing direct KV allocation count';print('PASS diagnostic metrics including KV counters')
finally:
 p.terminate()
 try:p.wait(timeout=10)
 except subprocess.TimeoutExpired:p.kill();p.wait()
