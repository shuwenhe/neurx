import json,pathlib,tempfile,sqlite3
from spool import Spool,SpoolError
p=pathlib.Path(__file__).parent;cases=[]
with tempfile.TemporaryDirectory(dir='/tmp') as d:
 s=Spool(pathlib.Path(d)/'s.db',max_count=4,max_payload=5,max_bytes=6);s.put(1,b'12345')
 try:s.put(2,b'12');raise AssertionError('byte capacity not enforced')
 except SpoolError as e:assert 'capacity' in str(e);cases.append({'test':'payload_byte_limit','status':'PASS','error':str(e)})
 s.db.execute("CREATE TRIGGER reject_insert BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'injected commit error'); END");s.db.commit()
 try:s.put(2,b'1');raise AssertionError('injected failure not detected')
 except sqlite3.IntegrityError as e:cases.append({'test':'injected_transaction_failure','status':'PASS','error':str(e)})
 assert s.pending()==[(1,b'12345')];s.close()
(p/'09_negative_controls.json').write_text(json.dumps({'status':'PENDING','scope':'isolated SQLite fixture; no native sender or network','cases':cases,'limitations':['payload quota does not bound SQLite database or WAL bytes','actual filesystem full, process crash and corruption not tested']},indent=2)+'\n');print('PASS',len(cases),'fixture controls')
