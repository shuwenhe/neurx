import pathlib,struct,subprocess,sys
p=pathlib.Path(sys.argv[1]);base=(9475016+31)//32*32
for name,offset,size in [('blk.0.attn_k_b.weight',438628352,22),('output.weight',0,210)]:
 with p.open('rb') as f:f.seek(base+offset);b=f.read(size)
 if size==22:
  d=struct.unpack_from('<e',b)[0]; codes=[]
  for i in range(32):
   nib=(b[6+i]%16 if i<16 else b[6+i-16]//16); bit=(b[2+i//8]>>(i%8))%2;codes.append(d*(nib+16*bit-16))
 else:
  d=struct.unpack_from('<e',b,208)[0];codes=[]
  for i in range(256):
   h,j=divmod(i,128);plane,l=divmod(j,32);lo=b[64*h+l+32*(plane%2)];lo=lo%16 if plane<2 else lo//16; hi=(b[128+32*h+l]>>(2*plane))%4
   scale=struct.unpack_from('<b',b,192+i//16)[0];codes.append(d*scale*(lo+16*hi-32))
 r=subprocess.run(['/tmp/neurx_glm47_mixed',str(p),name],capture_output=True,text=True,check=True);values=list(map(float,r.stdout.splitlines()));assert len(values)==len(codes)
 error=max(abs(x-y) for x,y in zip(values,codes));assert error<1e-6,error
 print(f'PASS {name}: {len(values)} values, max absolute error {error:.9g}')
