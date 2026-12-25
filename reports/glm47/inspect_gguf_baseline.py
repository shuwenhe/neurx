import struct, collections, os, sys
p=sys.argv[1]
f=open(p,'rb')
def read(n):
 b=f.read(n)
 if len(b)!=n: raise EOFError(f'truncated at {f.tell()}')
 return b
def u32(): return struct.unpack('<I',read(4))[0]
def u64(): return struct.unpack('<Q',read(8))[0]
def s(): return read(u64()).decode('utf8')
def val(t):
 fm={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
 if t in fm: return struct.unpack('<'+fm[t],read(struct.calcsize(fm[t])))[0]
 if t==8: return s()
 if t==9:
  subtype=u32(); n=u64(); values=[val(subtype) for _ in range(n)]; return f'array(type={subtype}, count={n})'
 raise ValueError(t)
magic=read(4); ver=u32(); nt=u64(); nk=u64(); print('header',magic,ver,'tensors',nt,'metadata',nk,'file_bytes',os.fstat(f.fileno()).st_size)
meta={}
for i in range(nk):
 k=s(); t=u32(); meta[k]=val(t)
for k,v in meta.items(): print('metadata',k,repr(v))
counts=collections.Counter(); examples={}; entries=[]
for i in range(nt):
 name=s(); n=u32(); dims=[u64() for _ in range(n)]; t=u32(); off=u64(); counts[t]+=1; examples.setdefault(t,(name,dims,off)); entries.append((name,dims,t,off))
print('tensor_types',dict(counts)); print('type_examples',examples); print('directory_end',f.tell()); print('tensor_listing:')
for x in entries: print(*x)
