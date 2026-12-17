"""Host-only transactional checkpoint experiment; not connected to native gateway."""
import sqlite3
class SpoolError(Exception):pass
class Spool:
 def __init__(self,path,max_count=3,max_payload=256,max_bytes=512):
  self.db=sqlite3.connect(path);self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL');self.db.execute('CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,payload BLOB NOT NULL,acked INTEGER NOT NULL DEFAULT 0)');self.db.commit();self.max_count=max_count;self.max_payload=max_payload;self.max_bytes=max_bytes
 def put(self,seq,payload):
  if len(payload)>self.max_payload:raise SpoolError('oversize')
  with self.db:
   row=self.db.execute('SELECT payload FROM events WHERE seq=?',(seq,)).fetchone()
   if row:
    if row[0]!=payload:raise SpoolError('conflicting identity')
    return 'duplicate'
   count,size,last=self.db.execute('SELECT count(*),coalesce(sum(length(payload)),0),coalesce(max(seq),0) FROM events').fetchone()
   if count>=self.max_count or size+len(payload)>self.max_bytes:raise SpoolError('capacity')
   if seq!=last+1:raise SpoolError('gap')
   self.db.execute('INSERT INTO events(seq,payload) VALUES(?,?)',(seq,payload))
  return 'accepted'
 def ack(self,seq):
  with self.db:
   row=self.db.execute('SELECT acked FROM events WHERE seq=?',(seq,)).fetchone()
   if not row:raise SpoolError('unknown ack')
   pending=self.db.execute('SELECT min(seq) FROM events WHERE acked=0').fetchone()[0]
   if row[0]:return 'duplicate'
   if seq!=pending:raise SpoolError('out-of-order ack')
   self.db.execute('UPDATE events SET acked=1 WHERE seq=?',(seq,))
  return 'checkpointed'
 def pending(self):return self.db.execute('SELECT seq,payload FROM events WHERE acked=0 ORDER BY seq').fetchall()
 def close(self):self.db.close()
