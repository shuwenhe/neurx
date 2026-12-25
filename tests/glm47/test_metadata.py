import struct, subprocess, tempfile
u32=lambda x:struct.pack('<I',x)
u64=lambda x:struct.pack('<Q',x)
def s(x): b=x.encode(); return u64(len(b))+b
def meta(k,t,v): return s(k)+u32(t)+v
m=(meta('u',4,u32(123))+meta('i',5,struct.pack('<i',-17))+meta('f',6,struct.pack('<f',1.5))+meta('b',7,b'\x01')+meta('a',9,u32(8)+u64(2)+s('hello')+s('world'))+meta('n',9,u32(2)+u64(3)+struct.pack('<HHH',2,5,9))+meta('signed',9,u32(5)+u64(2)+struct.pack('<ii',1,-2)))
h=b'GGUF'+u32(3)+u64(0)+u64(7)+m
h+=bytes(-len(h)%32)
with tempfile.NamedTemporaryFile() as f:
 f.write(h);f.flush();subprocess.run(['/tmp/neurx_glm47_metadata',f.name],check=True)
