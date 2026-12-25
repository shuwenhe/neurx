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
 dims,t,off=entries['token_embd.weight'];entries['embedding_row']=([2048,1],t,off);x=tensor('embedding_row')[0]
 def norm(v,name,eps):
  w=tensor(prefix+name)[0];return v/np.sqrt(np.mean(v*v)+eps)*w
 normalized=norm(x,'attn_norm.weight',1e-5)
 kv=tensor(prefix+'attn_kv_a_mqa.weight')@normalized
 latent=norm(kv[:512],'attn_kv_a_norm.weight',1e-6)
 name=prefix+'attn_v_b.weight'; dims,t,off=entries[name];entries['flattened_v']=([512,5120],t,off)
 values=tensor('flattened_v')@latent
 attention=tensor(prefix+'attn_output.weight')@values
 residual=x+attention;ffn=norm(residual,'ffn_norm.weight',1e-5)
 bias=tensor(prefix+'exp_probs_b.bias')[0];router=tensor(prefix+'ffn_gate_inp.weight')@ffn
 prob=1/(1+np.exp(-router)); selected=np.argsort(-(prob+bias),kind='stable')[:4]; weights=1.8*prob[selected]/sum(prob[selected])
 def mlp(gate,up,down,e=None):
  g=tensor(prefix+gate,e)@ffn;u=tensor(prefix+up,e)@ffn;return tensor(prefix+down,e)@(g/(1+np.exp(-g))*u)
 moe=np.zeros(2048)
 for i,w in zip(selected,weights):moe+=w*mlp('ffn_gate_exps.weight','ffn_up_exps.weight','ffn_down_exps.weight',int(i))
 moe+=mlp('ffn_gate_shexp.weight','ffn_up_shexp.weight','ffn_down_shexp.weight');result=residual+moe
 lines=open(output).read().splitlines();ids=[int(z.split()[1]) for z in lines if z.startswith('expert ')];assert list(selected)==ids,(selected,ids)
 for name,ref in [('normalized_input',normalized),('kv',kv),('attention',attention),('residual',residual),('ffn',ffn),('moe',moe),('output',result)]:
  actual=np.array([float(z.split()[2]) for z in lines if z.startswith(name+' ')]);assert len(actual)==len(ref),(name,len(actual),len(ref));error=np.max(np.abs(actual-ref));relative=np.linalg.norm(actual-ref)/(np.linalg.norm(ref)+1e-30);print(f'{name} max_abs={error:.9g} relative_l2={relative:.9g}');assert error<0.003 and relative<0.0001,(name,error,relative)
 print(f'PASS restricted one-token layer={layer} experts={ids}; independent float64 reference')
