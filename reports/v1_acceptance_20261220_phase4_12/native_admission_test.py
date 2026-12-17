import os,json,socket,struct,subprocess,tempfile,pathlib,time
from spool import Spool
p=pathlib.Path(__file__).parent;a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(b.fileno());cmd=['/tmp/neurx-phase412-native'];proc=subprocess.Popen(cmd,env=env,pass_fds=(b.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);b.close();native=[];start=time.monotonic()
with tempfile.TemporaryDirectory(dir='/tmp') as d:
 path=pathlib.Path(d)/'spool.db';spool=Spool(path,max_count=10,max_payload=256,max_bytes=2048);a.settimeout(10)
 try:
  for i in range(1,5):
   data=a.recv(1024);v,_,seq=struct.unpack_from('=IIQ',data);assert v==1 and seq==i;assert spool.put(seq,data)=='accepted';native.append(seq);a.sendall(struct.pack('=Q',seq))
  out,err=proc.communicate(timeout=10);assert proc.returncode==0 and 'durable_ack=4' in out;pending=[i for i,_ in spool.pending()];assert pending==native;before={x.name:x.stat().st_size for x in pathlib.Path(d).iterdir()};spool.close();reopened=Spool(path,max_count=10,max_payload=256,max_bytes=2048);assert [i for i,_ in reopened.pending()]==native;reopened.close();result={'status':'PASS','scope':'actual diagnostic scheduler host events, native socket then SQLite commit then admission ACK; not gateway, end-to-end controller or crash durability','command':cmd,'native_events':native,'spooled_pending':pending,'sizes_while_open':before,'stdout':out,'stderr':err,'exit_code':proc.returncode,'duration_s':time.monotonic()-start}
 except Exception as e:
  result={'status':'FAIL','error':repr(e),'native_events':native};proc.kill();proc.communicate();spool.close()
 finally:a.close()
(p/'02_native_admission_integration.json').write_text(json.dumps(result,indent=2)+'\n');print(result['status'],result.get('stdout',''),result.get('error',''))
