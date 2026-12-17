import tempfile,pathlib,json
from durable_store import Store,StoreError
p=pathlib.Path(__file__).parent;results=[]
with tempfile.TemporaryDirectory(dir='/tmp') as d:
 path=pathlib.Path(d)/'events.db';s=Store(path,2);assert s.accept(1,10,1,b'first')=='accepted';s.close();s=Store(path,2);assert s.accept(1,10,1,b'first')=='duplicate';results.append({'case':'controller_restart_and_identical_replay','status':'PASS'})
 for name,args,expected in [('conflict',(1,10,1,b'changed'),'conflicting'),('gap',(3,10,1,b'next'),'sequence gap')]:
  try:s.accept(*args);raise AssertionError('fault not detected')
  except StoreError as e:assert expected in str(e);results.append({'case':name,'status':'PASS','observed':str(e)})
 assert s.accept(2,11,2,b'second')=='accepted'
 try:s.accept(3,12,2,b'third');raise AssertionError('capacity not enforced')
 except StoreError as e:assert 'capacity' in str(e);results.append({'case':'record_capacity','status':'PASS','observed':str(e)})
 s.close()
(p/'05_deduplication.json').write_text(json.dumps({'status':'PASS','scope':'isolated local SQLite fixture, not wired to controller or native transport','cases':results},indent=2)+'\n');print('PASS',len(results),'durable store controls')
