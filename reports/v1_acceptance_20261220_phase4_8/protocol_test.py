import socket,threading,tempfile,os,struct,zlib,json,time
from pathlib import Path
import protocol
P=Path(__file__).parent
results=[]
def case(name,fn):
 t=time.monotonic()
 try: detail=fn();status='PASS'
 except Exception as e:status='FAIL';detail=repr(e)
 results.append({'name':name,'status':status,'detail':detail,'duration_s':round(time.monotonic()-t,5)});print(name,status,flush=True)
def delivery():
 a,b=socket.socketpair();records=[];errors=[]
 with tempfile.TemporaryDirectory(dir='/tmp') as d:
  path=Path(d)/'evidence';t=threading.Thread(target=lambda:protocol.consume(b,path,records,errors));t.start();report=protocol.produce(a,[(i,1,b'event') for i in range(1,416)]);t.join(15);assert not t.is_alive() and not errors,(errors,t.is_alive());assert report['acked']==415 and report['eos_ack'] and len(records)==415;assert len(path.read_bytes().splitlines())==415;a.close();b.close();return report
def frame_controls():
 f=protocol.encode(protocol.EVENT,1,2,3,b'x');assert protocol.decode(f).sequence==1
 for bad in (f[:-1]+bytes([f[-1]^1]),f[:8],protocol.PREFIX.pack(protocol.LIMIT+1)):
  try:protocol.decode(bad);raise AssertionError('bad frame accepted')
  except protocol.ProtocolError:pass
 return {'cases':['checksum','truncation','oversize']}
def fault_eos():
 a,b=socket.socketpair();records=[];errors=[]
 with tempfile.TemporaryDirectory(dir='/tmp') as d:
  t=threading.Thread(target=lambda:protocol.consume(b,Path(d)/'out',records,errors));t.start();a.sendall(protocol.encode(protocol.EVENT,2,1,1,b'x'));t.join(5);a.close();b.close();assert errors and 'sequence' in errors[0],errors;return errors
for n,f in [('415_acknowledged_eos',delivery),('frame_validation',frame_controls),('sequence_gap',fault_eos)]:case(n,f)
(P/'transport_tests.json').write_text(json.dumps({'status':'PASS' if all(r['status']=='PASS' for r in results) else 'FAIL','results':results},indent=2)+'\n')
if any(r['status']!='PASS' for r in results):raise SystemExit(1)
