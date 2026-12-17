import json,os,pathlib,socket,sqlite3,struct,subprocess,threading,time,sys,tempfile
import protocol
from durable_store import Store
P=pathlib.Path(__file__).parent;fmt=struct.Struct('=IIQQQQq24s32s24s');native,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);child.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,1048576);env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(child.fileno());cmd=['/tmp/neurx-phase47-host/neurx_serve'];proc=subprocess.Popen(cmd,env=env,pass_fds=(child.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);child.close();a,b=socket.socketpair();base=P/'native_spool_evidence';base.mkdir(exist_ok=False);spool=Store(base/'spool.db',limit=1000);stats={'native_received':0,'spooled':0,'sent':0,'acked':0,'controller_persisted':0,'duplicates':0,'errors':[]};start=time.monotonic()
def consumer():
 store=Store(base/'controller.db',limit=1000)
 try:
  while True:
   f=protocol.read(b)
   if f.kind==protocol.EVENT:
    state=store.accept(f.sequence,f.request,f.owner,f.payload);stats['controller_persisted']+=state=='accepted';stats['duplicates']+=state=='duplicate';b.sendall(protocol.encode(protocol.ACK,f.sequence,0,0,b''))
   elif f.kind==protocol.EOS:
    assert f.sequence==stats['controller_persisted'] and struct.unpack('!Q',f.payload)[0]==f.sequence;b.sendall(protocol.encode(protocol.EOS_ACK,f.sequence,0,0,b''));return
   else:raise RuntimeError('unexpected frame')
 except Exception as e:stats['errors'].append('controller: '+repr(e))
 finally:store.close()
t=threading.Thread(target=consumer);t.start();status='FAIL'
try:
 native.settimeout(15);a.settimeout(15)
 while True:
  data=native.recv(1024)
  if not data:break
  if len(data)!=fmt.size:raise ValueError('native frame size')
  ver,_,seq,req,owner,*_=fmt.unpack(data)
  if ver!=1 or seq!=stats['native_received']+1:raise ValueError('native sequence gap')
  stats['native_received']+=1;assert spool.accept(seq,req,owner,data)=='accepted';stats['spooled']+=1
  a.sendall(protocol.encode(protocol.EVENT,seq,req,owner,data));stats['sent']+=1;ack=protocol.read(a)
  if ack.kind!=protocol.ACK or ack.sequence!=seq:raise ValueError('wrong ACK')
  stats['acked']+=1
 count=stats['native_received'];a.sendall(protocol.encode(protocol.EOS,count,0,0,struct.pack('!Q',count)));ack=protocol.read(a);assert ack.kind==protocol.EOS_ACK and ack.sequence==count;t.join(10);assert not t.is_alive() and not stats['errors'];assert count==stats['spooled']==stats['acked']==stats['controller_persisted']==415;status='PASS'
except Exception as e:stats['errors'].append('bridge: '+repr(e))
finally:
 a.close();native.close();t.join(10);b.close();out,err=proc.communicate(timeout=20);spool_bytes=sum(p.stat().st_size for p in base.glob('*') if p.is_file());spool.close()
result={'status':status,'scope':'actual diagnostic Runtime registry events, 1000-record SQLite spool plus separate SQLite controller; no native sender counters, no HTTP, no reconnect','command':cmd,'stats':stats,'max_total_sqlite_bytes_sampled':spool_bytes,'exit_code':proc.returncode,'stdout':out,'stderr':err,'duration_s':time.monotonic()-start};(P/'03_durable_spool_integration.json').write_text(json.dumps(result,indent=2)+'\n');print(status,json.dumps(stats),flush=True);sys.exit(status!='PASS')
