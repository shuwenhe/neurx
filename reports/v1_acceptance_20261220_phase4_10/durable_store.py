"""Isolated durable deduplication experiment, not connected to the gateway."""
import sqlite3
class StoreError(Exception):pass
class Store:
 def __init__(self,path,limit=1000):
  self.db=sqlite3.connect(path);self.limit=limit;self.db.execute('PRAGMA synchronous=FULL');self.db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, request INTEGER NOT NULL, owner INTEGER NOT NULL, payload BLOB NOT NULL)');self.db.commit()
 def accept(self,seq,req,owner,payload):
  row=self.db.execute('SELECT request,owner,payload FROM events WHERE seq=?',(seq,)).fetchone()
  if row is not None:
   if row!=(req,owner,payload):raise StoreError('conflicting event identity')
   return 'duplicate'
  count,last=self.db.execute('SELECT COUNT(*),COALESCE(MAX(seq),0) FROM events').fetchone()
  if count>=self.limit:raise StoreError('capacity')
  if seq!=last+1:raise StoreError('sequence gap')
  with self.db:self.db.execute('INSERT INTO events VALUES (?,?,?,?)',(seq,req,owner,payload))
  return 'accepted'
 def close(self):self.db.close()
