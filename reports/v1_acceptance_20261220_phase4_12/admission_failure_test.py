import json,os,pathlib,socket,subprocess,tempfile,struct
from spool import Spool
p=pathlib.Path(__file__).parent;a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(b.fileno());proc=subprocess.Popen(['/tmp/neurx-phase412-native'],env=env,pass_fds=(b.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);b.close()
with tempfile.TemporaryDirectory(dir='/tmp') as d:
 spool=Spool(pathlib.Path(d)/'f.db',max_count=10,max_payload=256,max_bytes=2048);spool.db.execute("CREATE TRIGGER fail_insert BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'injected admission failure'); END");spool.db.commit();data=a.recv(1024);seq=struct.unpack_from('=IIQ',data)[2];err=None
 try:spool.put(seq,data)
 except Exception as e:err=str(e)
 pending=spool.pending();out,stderr=proc.communicate(timeout=10);ok=err and 'injected admission failure' in err and not pending and proc.returncode!=0 and 'durable_ack=0' in out;result={'status':'PASS' if ok else 'FAIL','scope':'native scheduler host event with injected SQLite trigger failure; no disk full or persistent failure ledger','seq':seq,'spool_error':err,'spool_pending':pending,'producer_stdout':out,'producer_stderr':stderr,'producer_exit_code':proc.returncode};spool.close()
a.close();(p/'09_negative_controls.json').write_text(json.dumps({'status':'PENDING','cases':[result],'remaining':'all other requested integrated negative controls'},indent=2)+'\n');print(result['status'],out.strip(),err)
