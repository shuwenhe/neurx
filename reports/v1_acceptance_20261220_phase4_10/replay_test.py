import json,pathlib,socket,sqlite3,threading,sys
import protocol
from durable_store import Store
p=pathlib.Path(__file__).parent;base=p/'native_spool_evidence';a,b=socket.socketpair();observed={};errors=[]
def controller():
 store=Store(base/'controller.db',1000)
 try:
  f=protocol.read(b);observed['deduplication']=store.accept(f.sequence,f.request,f.owner,f.payload);b.sendall(protocol.encode(protocol.ACK,f.sequence,0,0,b''))
 except Exception as e:errors.append(repr(e))
 finally:store.close();b.close()
t=threading.Thread(target=controller);t.start();db=sqlite3.connect(base/'spool.db');row=db.execute('SELECT seq,request,owner,payload FROM events WHERE seq=1').fetchone();db.close();assert row;a.sendall(protocol.encode(protocol.EVENT,*row));ack=protocol.read(a);a.close();t.join();ok=ack.kind==protocol.ACK and ack.sequence==row[0] and observed.get('deduplication')=='duplicate' and not errors;result={'status':'PASS' if ok else 'FAIL','scope':'replay one already persisted actual native event from prior spool after reopening controller; not unacknowledged replay or crash recovery','sequence':row[0],'controller_result':observed,'ack_kind':ack.kind,'ack_sequence':ack.sequence,'errors':errors};(p/'04_ack_and_replay.json').write_text(json.dumps(result,indent=2)+'\n');print(result['status'],observed);sys.exit(not ok)
