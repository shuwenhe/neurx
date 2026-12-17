import json,pathlib,tempfile
from spool import Spool,SpoolError
p=pathlib.Path(__file__).parent;results=[]
with tempfile.TemporaryDirectory(dir='/tmp') as d:
 path=pathlib.Path(d)/'spool.db';s=Spool(path);assert s.put(1,b'first')=='accepted';assert s.put(2,b'second')=='accepted';assert s.ack(1)=='checkpointed';s.close();s=Spool(path);assert s.pending()==[(2,b'second')];results.append({'case':'restart_pending_replay','status':'PASS','pending':s.pending()[0][0]});assert s.put(2,b'second')=='duplicate'
 for name,fn,expected in [('conflict',lambda:s.put(2,b'bad'),'conflicting'),('gap',lambda:s.put(4,b'bad'),'gap'),('unknown_ack',lambda:s.ack(99),'unknown'),('oversize',lambda:s.put(3,b'x'*257),'oversize')]:
  try:fn();raise AssertionError('fault missed')
  except SpoolError as e:assert expected in str(e);results.append({'case':name,'status':'PASS','observed':str(e)})
 assert s.ack(2)=='checkpointed';assert s.ack(2)=='duplicate';sizes={f.name:f.stat().st_size for f in pathlib.Path(d).iterdir()};s.db.execute('PRAGMA wal_checkpoint(TRUNCATE)');after={f.name:f.stat().st_size for f in pathlib.Path(d).iterdir()};s.close()
(p/'05_ack_checkpoint.json').write_text(json.dumps({'status':'PASS','scope':'isolated SQLite host fixture, not connected to native events or controller','cases':results,'sizes_before_checkpoint':sizes,'sizes_after_checkpoint':after},indent=2)+'\n');print('PASS',len(results),'scoped checkpoint controls')
