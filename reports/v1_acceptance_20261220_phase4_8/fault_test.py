import socket,threading,tempfile,time,json,struct
from pathlib import Path
import protocol
p=Path(__file__).parent;rows=[]
def case(name,fn):
 try:r=fn();rows.append({'case':name,'status':'PASS','detail':r})
 except Exception as e:rows.append({'case':name,'status':'FAIL','detail':repr(e)})
 print(name,rows[-1]['status'],flush=True)
def consumer_inject(data,expected):
 a,b=socket.socketpair();records=[];errors=[]
 with tempfile.TemporaryDirectory(dir='/tmp') as d:
  t=threading.Thread(target=lambda:protocol.consume(b,Path(d)/'evidence',records,errors));t.start();a.sendall(data);a.shutdown(socket.SHUT_WR);t.join(7);a.close();b.close();assert not t.is_alive() and errors and expected in errors[0],errors;return {'errors':errors,'accepted':records}
def bad_crc():
 x=protocol.encode(protocol.EVENT,1,1,1,b'a');return consumer_inject(x[:-1]+bytes([x[-1]^1]),'checksum')
def truncated():return consumer_inject(protocol.encode(protocol.EVENT,1,1,1,b'a')[:-2],'premature EOF')
def oversize():return consumer_inject(protocol.PREFIX.pack(protocol.LIMIT+1),'invalid length')
def wrong_eos():return consumer_inject(protocol.encode(protocol.EOS,1,0,0,struct.pack('!Q',1)),'EOS count')
def producer_bad_ack():
 a,b=socket.socketpair()
 def peer():protocol.read(b);b.sendall(protocol.encode(protocol.ACK,2,0,0,b''));b.close()
 t=threading.Thread(target=peer);t.start();error=None
 try:protocol.produce(a,[(1,1,b'a')])
 except Exception as e:error=str(e)
 t.join();a.close();assert error and 'invalid ACK' in error,error;return error
def disconnect():
 a,b=socket.socketpair();b.close();error=None
 try:protocol.produce(a,[(1,1,b'a')])
 except Exception as e:error=type(e).__name__
 a.close();assert error;return error
for name,fn in [('checksum',bad_crc),('truncated_frame',truncated),('oversized_frame',oversize),('eos_wrong_count',wrong_eos),('out_of_order_ack',producer_bad_ack),('disconnect_before_event',disconnect)]:case(name,fn)
(p/'06_transport_fault_injection.json').write_text(json.dumps({'status':'PENDING','scope':'isolated protocol prototype; only listed faults executed','cases':rows},indent=2)+'\n')
if any(r['status']!='PASS' for r in rows):raise SystemExit(1)
