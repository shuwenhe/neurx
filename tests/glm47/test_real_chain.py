import math, pathlib, struct, subprocess, sys
p=pathlib.Path(sys.argv[1]); base=(9475016+31)//32*32
with p.open('rb') as f:
 f.seek(base+260206592); data=f.read(8*144)
 f.seek(base+260198400); weights=struct.unpack('<2048f',f.read(8192))
x=[]
for off in range(0,len(data),144):
 b=data[off:off+144]; d,m=struct.unpack_from('<ee',b); s=b[4:16]
 for g in range(8):
  if g<4: scale,minimum=s[g]%64,s[g+4]%64
  else: scale,minimum=(s[g+4]%16)+16*(s[g-4]//64),(s[g+4]//16)+16*(s[g]//64)
  for j in range(32):
   code=b[16+(g//2)*32+j]; code=code//16 if g%2 else code%16
   x.append(d*scale*code-m*minimum)
scale=1/math.sqrt(sum(v*v for v in x)/len(x)+1e-5)
y=[a*scale*b for a,b in zip(x,weights)]
a=subprocess.run(['/tmp/neurx_glm47_real_chain',str(p)],capture_output=True,text=True,check=True).stdout
b=subprocess.run(['/tmp/neurx_glm47_real_chain',str(p)],capture_output=True,text=True,check=True).stdout
assert a==b, 'nondeterministic output'
values=[tuple(map(float,line.split())) for line in a.splitlines()]; assert len(values)==2048
xe=max(abs(v[0]-ref) for v,ref in zip(values,x)); ye=max(abs(v[1]-ref) for v,ref in zip(values,y))
assert xe<1e-6 and ye<2e-5,(xe,ye)
print(f'PASS 2048 decoded embeddings -> RMSNorm; max abs error decode={xe:.9g}, norm={ye:.9g}; two identical runs')
