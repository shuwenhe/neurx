"""Isolated host prototype: stop-and-wait framing; not connected to inference."""
import json,os,socket,struct,zlib
from dataclasses import dataclass
EVENT,ACK,EOS,EOS_ACK,ERROR=1,2,3,4,5
VERSION=1;LIMIT=4096;PREFIX=struct.Struct('!I');HEADER=struct.Struct('!BBQQQI');CRC=struct.Struct('!I')
class ProtocolError(Exception):pass
@dataclass(frozen=True)
class Frame:
 kind:int;sequence:int;request:int;owner:int;payload:bytes
def encode(kind,seq,request,owner,payload):
 if kind not in (EVENT,ACK,EOS,EOS_ACK,ERROR):raise ProtocolError('frame type')
 data=HEADER.pack(VERSION,kind,seq,request,owner,len(payload))+payload
 body=data+CRC.pack(zlib.crc32(data));
 if len(body)>LIMIT:raise ProtocolError('oversize')
 return PREFIX.pack(len(body))+body
def decode(data):
 if len(data)<PREFIX.size:raise ProtocolError('truncated prefix')
 length=PREFIX.unpack(data[:4])[0]
 if length>LIMIT or length<HEADER.size+CRC.size or len(data)!=length+4:raise ProtocolError('invalid length')
 body=data[4:];content=body[:-4]
 if zlib.crc32(content)!=CRC.unpack(body[-4:])[0]:raise ProtocolError('checksum')
 ver,kind,seq,request,owner,n=HEADER.unpack(content[:HEADER.size]);payload=content[HEADER.size:]
 if ver!=VERSION or kind not in (EVENT,ACK,EOS,EOS_ACK,ERROR) or n!=len(payload):raise ProtocolError('invalid header')
 return Frame(kind,seq,request,owner,payload)
def exact(sock,n):
 buf=bytearray()
 while len(buf)<n:
  chunk=sock.recv(n-len(buf))
  if not chunk:raise ProtocolError('premature EOF')
  buf.extend(chunk)
 return bytes(buf)
def read(sock):
 prefix=exact(sock,4);n=PREFIX.unpack(prefix)[0]
 if n>LIMIT or n<HEADER.size+CRC.size:raise ProtocolError('invalid length')
 return decode(prefix+exact(sock,n))
def produce(sock,events):
 sock.settimeout(5);generated=sent=acked=0
 for req,owner,payload in events:
  generated+=1;sock.sendall(encode(EVENT,generated,req,owner,payload));sent+=1;ack=read(sock)
  if ack.kind!=ACK or ack.sequence!=generated:raise ProtocolError('invalid ACK')
  acked+=1
 sock.sendall(encode(EOS,generated,0,0,struct.pack('!Q',generated)));e=read(sock)
 if e.kind!=EOS_ACK or e.sequence!=generated:raise ProtocolError('invalid EOS ACK')
 return {'generated':generated,'sent':sent,'acked':acked,'pending':sent-acked,'eos_ack':True,'max_in_flight':1}
def consume(sock,path,records,errors):
 sock.settimeout(5);seq=0
 try:
  with open(path,'xb',buffering=0) as f:
   while True:
    frame=read(sock)
    if frame.kind==EVENT:
     if frame.sequence!=seq+1:raise ProtocolError('event sequence gap or duplicate')
     line=json.dumps({'sequence':frame.sequence,'request':frame.request,'owner':frame.owner,'payload_hex':frame.payload.hex()}).encode()+b'\n';f.write(line);os.fsync(f.fileno());seq+=1;records.append(frame.sequence);sock.sendall(encode(ACK,seq,0,0,b''))
    elif frame.kind==EOS:
     if frame.sequence!=seq or len(frame.payload)!=8 or struct.unpack('!Q',frame.payload)[0]!=seq:raise ProtocolError('EOS count')
     sock.sendall(encode(EOS_ACK,seq,0,0,b''));return
    else:raise ProtocolError('unexpected frame')
 except Exception as e:errors.append(str(e))
