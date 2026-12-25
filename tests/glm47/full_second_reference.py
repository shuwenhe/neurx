"""Independent vectorized scalar-formula check of real GGUF MoE, not an inference engine."""
import ast,mmap,os,re,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
path,first,second=sys.argv[1],sys.argv[2],sys.argv[3]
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
  elif t==6:
   d=b[:,0:2].copy().view('<f2').astype(np.float64).reshape(-1);out=np.empty((nb,32),dtype=np.float64)
   for i in range(32):
    v=b[:,6+i%16].astype(np.uint16);v=v%16 if i<16 else v//16
    bit=(b[:,2+i//8]//(1<<(i%8)))%2
    out[:,i]=d*((v+16*bit).astype(np.int16)-16)
  else:raise ValueError(t)
  return out.reshape(rows,cols)
 def readtrace(path):
  layers={};hidden=[];logits=[]
  for line in open(path):
   z=line.split()
   if z[0]=='layer':layers.setdefault(int(z[1]),[]).append(float(z[3]))
   elif z[0]=='hidden':hidden.append(float(z[2]))
   elif z[0]=='logit':logits.append(float(z[2]))
  assert len(layers)==47 and len(hidden)==2048 and len(logits)==154880
  return layers,np.array(hidden),np.array(logits)
 first_layers,_,_=readtrace(first); second_layers,actual_hidden,actual_logits=readtrace(second)
 dims,t,off=entries['token_embd.weight'];entries['embed0']=([2048,1],t,off);entries['embed1']=([2048,1],t,off+8*144)
 def rope(v,pos):
  v=v.copy();i=np.arange(len(v)//2);a=v[::2].copy();b=v[1::2].copy();angle=pos*1000000.**(-2*i/len(v));v[::2]=a*np.cos(angle)-b*np.sin(angle);v[1::2]=a*np.sin(angle)+b*np.cos(angle);return v
 for layer in [0,1,23,46]:
  prefix=f'blk.{layer}.'
  x0=tensor('embed0')[0] if layer==0 else np.array(first_layers[layer-1]);x1=tensor('embed1')[0] if layer==0 else np.array(second_layers[layer-1]);actual=np.array(second_layers[layer])
  def norm(v,name,eps):return v/np.sqrt(np.mean(v*v)+eps)*tensor(prefix+name)[0]
  q_in=norm(x1,'attn_norm.weight',1e-5);qa=norm(tensor(prefix+'attn_q_a.weight')@q_in,'attn_q_a_norm.weight',1e-6);q=(tensor(prefix+'attn_q_b.weight')@qa).reshape(20,256)
  kvs=[];ks=[]
  for pos,x in enumerate((x0,x1)):
   n=norm(x,'attn_norm.weight',1e-5);kv=tensor(prefix+'attn_kv_a_mqa.weight')@n;kvs.append(norm(kv[:512],'attn_kv_a_norm.weight',1e-6));ks.append(rope(kv[512:],pos))
  heads=[]
  for h in range(20):
   qh=q[h].copy();qh[192:]=rope(qh[192:],1);kb=tensor(prefix+'attn_k_b.weight',h);vb=tensor(prefix+'attn_v_b.weight',h);scores=np.array([(qh[:192]@(kb.T@kvs[t])+qh[192:]@ks[t])/16 for t in range(2)]);p=np.exp(scores-max(scores));p/=sum(p);heads.extend(p[0]*(vb@kvs[0])+p[1]*(vb@kvs[1]))
  residual=x1+tensor(prefix+'attn_output.weight')@np.array(heads);ffn=norm(residual,'ffn_norm.weight',1e-5)
  def mlp(gate,up,down,e=None):
   g=tensor(prefix+gate,e)@ffn;u=tensor(prefix+up,e)@ffn;return tensor(prefix+down,e)@(g/(1+np.exp(-g))*u)
  if layer==0:feed=mlp('ffn_gate.weight','ffn_up.weight','ffn_down.weight')
  else:
   bias=tensor(prefix+'exp_probs_b.bias')[0];router=tensor(prefix+'ffn_gate_inp.weight')@ffn;p=1/(1+np.exp(-router));ids=np.argsort(-(p+bias),kind='stable')[:4];weights=1.8*p[ids]/sum(p[ids]);feed=np.zeros(2048)
   for i,w in zip(ids,weights):feed+=w*mlp('ffn_gate_exps.weight','ffn_up_exps.weight','ffn_down_exps.weight',int(i))
   feed+=mlp('ffn_gate_shexp.weight','ffn_up_shexp.weight','ffn_down_shexp.weight')
  reference=residual+feed;error=np.max(abs(actual-reference));relative=np.linalg.norm(actual-reference)/(np.linalg.norm(reference)+1e-30);print(f'second layer={layer} max_abs={error:.9g} relative_l2={relative:.9g}');assert error<0.003 and relative<0.0002
 final=np.array(second_layers[46]);hidden=final/np.sqrt(np.mean(final*final)+1e-5)*tensor('output_norm.weight')[0];error=np.max(abs(hidden-actual_hidden));print(f'second hidden max_abs={error:.9g}');assert error<0.003
 dims,t,off=entries['output.weight'];selected=[0,1,19,100,1024,154879,int(np.argmax(actual_logits))]
 for row in selected:
  entries['output_row']=([2048,1],t,off+row*8*210);reference=tensor('output_row')[0]@hidden;error=abs(reference-actual_logits[row]);print(f'second logit={row} abs_error={error:.9g}');assert error<0.003
 print('PASS second-position selected layers and logits against expanded causal reference')
