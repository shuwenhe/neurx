"""Independent vectorized scalar-formula check of real GGUF MoE, not an inference engine."""
import ast,mmap,os,re,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
path,layer,output=sys.argv[1],int(sys.argv[2]),sys.argv[3]
entries={}
for line in open('reports/glm47/GGUF_INVENTORY.txt').read().split('tensor_listing:\n',1)[1].splitlines():
 m=re.fullmatch(r'(\S+) (\[[^]]+\]) (\d+) (\d+)',line)
 if m:entries[m[1]]=(ast.literal_eval(m[2]),int(m[3]),int(m[4]))
base=(9475016+31)//32*32
with open(path,'rb') as f:
 mm=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
 def tensor(name,expert=None):
  dims,t,offset=entries[name];cols,rows=dims[:2] if len(dims)>1 else (dims[0],1)
  if t==0:
   a=np.frombuffer(mm,dtype='<f4',count=cols*rows,offset=base+offset).astype(np.float64)
   return a.reshape(rows,cols)
  block=32 if t==6 else 256;size={6:22,12:144,14:210}[t]; nb=cols*rows//block
  if expert is not None:offset+=expert*nb*size
  b=np.frombuffer(mm,dtype=np.uint8,count=nb*size,offset=base+offset).reshape(nb,size)
  if t==12:
   d=b[:,0:2].copy().view('<f2').astype(np.float64).reshape(-1);dm=b[:,2:4].copy().view('<f2').astype(np.float64).reshape(-1);sc=b[:,4:16].astype(np.uint16); out=np.empty((nb,256),dtype=np.float64)
   for g in range(8):
    if g<4:s= sc[:,g]%64;mn=sc[:,g+4]%64
    else:s=sc[:,g+4]%16+16*(sc[:,g-4]//64);mn=sc[:,g+4]//16+16*(sc[:,g]//64)
    q=b[:,16+(g//2)*32:16+(g//2+1)*32].astype(np.uint16);q=q//16 if g%2 else q%16
    out[:,g*32:(g+1)*32]=d[:,None]*s[:,None]*q-dm[:,None]*mn[:,None]
  elif t==14:
   d=b[:,208:210].copy().view('<f2').astype(np.float64).reshape(-1);out=np.empty((nb,256),dtype=np.float64)
   for h in range(2):
    for plane in range(4):
     lo=b[:,h*64+(plane%2)*32:h*64+(plane%2+1)*32].astype(np.uint16);lo=lo%16 if plane<2 else lo//16
     hi=(b[:,128+h*32:128+(h+1)*32]//(1<<(2*plane)))%4
     q=(lo+16*hi).astype(np.int16)-32
     sc=b[:,192+h*8+plane*2:192+h*8+plane*2+2].copy().view(np.int8).astype(np.float64)
     scale=np.repeat(sc,16,axis=1);start=h*128+plane*32
     out[:,start:start+32]=d[:,None]*scale*q
  else:raise ValueError(t)
  return out.reshape(rows,cols)
 prefix=f'blk.{layer}.'
 emb=tensor('token_embd.weight',0)[0] if False else None
 # Decode only the first embedding row, not the complete embedding table.
 dims,t,off=entries['token_embd.weight']; entries['embedding_row']=([2048,1],t,off); x=tensor('embedding_row')[0]
 bias=tensor(prefix+'exp_probs_b.bias')[0]; router=tensor(prefix+'ffn_gate_inp.weight')@x
 prob=1/(1+np.exp(-router)); selected=np.argsort(-(prob+bias),kind='stable')[:4]; weights=1.8*prob[selected]/sum(prob[selected])
 def mlp(gate,up,down,e=None):
  g=tensor(prefix+gate,e)@x; u=tensor(prefix+up,e)@x; return tensor(prefix+down,e)@(g/(1+np.exp(-g))*u)
 result=np.zeros(2048)
 for i,w in zip(selected,weights): result+=w*mlp('ffn_gate_exps.weight','ffn_up_exps.weight','ffn_down_exps.weight',int(i))
 result+=mlp('ffn_gate_shexp.weight','ffn_up_shexp.weight','ffn_down_shexp.weight')
 lines=open(output).read().splitlines(); ids=[int(z.split()[1]) for z in lines if z.startswith('expert ')]; actual=np.array([float(z.split()[2]) for z in lines if z.startswith('output ')]); actual_router=np.array([float(z.split()[2]) for z in lines if z.startswith('router ')])
 assert list(selected)==ids,(selected,ids)
 er=np.max(np.abs(actual_router-router)); eo=np.max(np.abs(actual-result)); rel=np.linalg.norm(actual-result)/(np.linalg.norm(result)+1e-30)
 assert er<2e-5 and eo<2e-5 and rel<2e-4,(er,eo,rel)
 print(f'PASS layer={layer} selected={ids} router_max_abs={er:.9g} output_max_abs={eo:.9g} output_relative_l2={rel:.9g}')
