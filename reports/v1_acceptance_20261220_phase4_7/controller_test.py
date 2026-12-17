import json,os,pathlib,socket,struct,subprocess,sys,time
p=pathlib.Path(__file__).parent;a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(b.fileno());cmd=['/tmp/neurx-phase47-host/neurx_serve'];proc=subprocess.Popen(cmd,env=env,pass_fds=(b.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);b.close();events=[];fmt=struct.Struct('=IIQQQQq24s32s24s');a.settimeout(30);error=None
try:
 while True:
  data=a.recv(1024)
  if not data:break
  if len(data)!=fmt.size:raise ValueError('invalid event length '+str(len(data)))
  ver,_,seq,req,owner,ticket,ns,src,kind,result=fmt.unpack(data)
  if ver!=1 or seq!=len(events)+1:raise ValueError('version or sequence gap')
  events.append({'version':ver,'sequence':seq,'request':req,'owner':owner,'ticket':ticket,'time_ns':ns,'source':src.split(b'\0')[0].decode(),'type':kind.split(b'\0')[0].decode(),'result':result.split(b'\0')[0].decode()})
  try:a.send(struct.pack('=Q',seq),socket.MSG_DONTWAIT)
  except (BlockingIOError,BrokenPipeError):pass
except Exception as e:error=repr(e)
finally:
 a.close();out,err=proc.communicate(timeout=30)
result={'command':cmd,'status':'PASS' if proc.returncode==0 and error is None and len(events)>0 and 'diagnostic_event_delivery_failure' not in err else 'FAIL','scope':'direct diagnostic Runtime registry method harness; no HTTP handler','exit_code':proc.returncode,'stdout':out,'stderr':err,'error':error,'events':events};(p/'02_controller_event_export.json').write_text(json.dumps(result,indent=2)+'\n');print(result['status'],'events',len(events),'error',error,flush=True);sys.exit(result['status']!='PASS')
