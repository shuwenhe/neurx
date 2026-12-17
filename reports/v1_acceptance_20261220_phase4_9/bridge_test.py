import json,os,pathlib,socket,struct,subprocess,threading,time,sys
import protocol
P=pathlib.Path(__file__).parent;native,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);child.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,1048576);a,b=socket.socketpair();env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(child.fileno());cmd=['/tmp/neurx-phase47-host/neurx_serve'];proc=subprocess.Popen(cmd,env=env,pass_fds=(child.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);child.close();records=[];errors=[];output=P/'gateway_controller_evidence.jsonl';fmt=struct.Struct('=IIQQQQq24s32s24s');events_received=0;peak_bytes=0
thread=threading.Thread(target=protocol.consume,args=(b,output,records,errors));thread.start();start=time.monotonic()
def events():
 global events_received,peak_bytes
 while True:
  data=native.recv(1024)
  if not data:return
  if len(data)!=fmt.size:raise protocol.ProtocolError('invalid native record size')
  ver,_,seq,req,owner,ticket,ns,src,kind,result=fmt.unpack(data)
  if ver!=1 or seq!=events_received+1:raise protocol.ProtocolError('native sequence gap')
  events_received+=1;peak_bytes=max(peak_bytes,len(data));yield req,owner,data
report={}
try:
 a.settimeout(10);native.settimeout(10);report=protocol.produce(a,events());thread.join(15);assert not thread.is_alive() and not errors,errors;assert len(records)==events_received==415,(len(records),events_received)
 status='PASS'
except Exception as e:status='FAIL';report['error']=repr(e)
finally:
 native.close();a.close();thread.join(6);b.close();out,err=proc.communicate(timeout=20)
result={'status':status,'scope':'actual diagnostic Runtime registry operation events through native socket and stop-and-wait bridge; no HTTP, scheduler events, reconnect or complete loss accounting','command':cmd,'native_received':events_received,'controller_persisted':len(records),'max_bridge_native_frame_bytes':peak_bytes,'transport':report,'controller_errors':errors,'gateway_exit_code':proc.returncode,'gateway_stdout':out,'gateway_stderr':err,'duration_s':time.monotonic()-start};(P/'02_gateway_native_event_delivery.json').write_text(json.dumps(result,indent=2)+'\n');print(status,'native',events_received,'persisted',len(records),flush=True);sys.exit(status!='PASS')
