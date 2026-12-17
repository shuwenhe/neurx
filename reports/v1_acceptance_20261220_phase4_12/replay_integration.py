import json,os,pathlib,socket,struct,subprocess,tempfile,threading
from spool import Spool
from durable_store import Store
import protocol
p=pathlib.Path(__file__).parent;result={'status':'FAIL','scope':'diagnostic scheduler native events through SQLite spool and separate SQLite controller; disconnect after controller commit before ACK; no gateway inference'}
with tempfile.TemporaryDirectory(dir='/tmp') as d:
 base=pathlib.Path(d);sp=Spool(base/'sp.db',max_count=10,max_payload=256,max_bytes=2048);a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(b.fileno());proc=subprocess.Popen(['/tmp/neurx-phase412-native'],env=env,pass_fds=(b.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);b.close()
 try:
  for i in range(1,5):
   data=a.recv(1024);seq=struct.unpack_from('=IIQ',data)[2];assert seq==i;assert sp.put(seq,data)=='accepted';a.sendall(struct.pack('=Q',seq))
  out,err=proc.communicate(timeout=10);assert proc.returncode==0
  cs=Store(base/'controller.db',10);pending=sp.pending();seq,data=pending[0];assert cs.accept(seq,10,7,data)=='accepted';cs.close();sp.close()
  # Simulate connection loss after controller commit and before producer checkpoint.
  sp=Spool(base/'sp.db',max_count=10,max_payload=256,max_bytes=2048);left,right=socket.socketpair();seen=[]
  def consume():
   c=Store(base/'controller.db',10)
   try:
    for _ in range(4):
     frame=protocol.read(right);seen.append(c.accept(frame.sequence,frame.request,frame.owner,frame.payload));right.sendall(protocol.encode(protocol.ACK,frame.sequence,0,0,b''))
   finally:c.close();right.close()
  t=threading.Thread(target=consume);t.start()
  for seq,data in sp.pending():
   left.sendall(protocol.encode(protocol.EVENT,seq,10,7,data));ack=protocol.read(left);assert ack.kind==protocol.ACK and ack.sequence==seq;assert sp.ack(seq)=='checkpointed'
  t.join(10);left.close();assert not t.is_alive() and seen==['duplicate','accepted','accepted','accepted'] and not sp.pending();sizes={f.name:f.stat().st_size for f in base.iterdir()};result.update(status='PASS',native_generated=4,controller_acceptance=seen,remaining_pending=0,database_sizes=sizes,native_stdout=out)
 except Exception as e:result['error']=repr(e);proc.poll() is None and proc.kill()
 finally:a.close();sp.close()
(p/'05_automatic_replay.json').write_text(json.dumps(result,indent=2)+'\n');print(result['status'],result.get('controller_acceptance'),result.get('error',''))
