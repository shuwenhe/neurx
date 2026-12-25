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
  elif t==6:
   d=b[:,0:2].copy().view('<f2').astype(np.float64).reshape(-1);out=np.empty((nb,32),dtype=np.float64)
   for i in range(32):
    v=b[:,6+i%16].astype(np.uint16);v=v%16 if i<16 else v//16
    bit=(b[:,2+i//8]//(1<<(i%8)))%2
    out[:,i]=d*((v+16*bit).astype(np.int16)-16)
  else:raise ValueError(t)
  return out.reshape(rows,cols)
 prefix=f'blk.{layer}.'
 def norm(v,name,eps):return v/np.sqrt(np.mean(v*v)+eps)*tensor(prefix+name)[0]
 def rope(v,pos):
  v=v.copy();dims=len(v); idx=np.arange(dims//2);angles=pos*1000000.**(-2*idx/dims);a=v[0::2].copy();b=v[1::2].copy();v[0::2]=a*np.cos(angles)-b*np.sin(angles);v[1::2]=a*np.sin(angles)+b*np.cos(angles);return v
 dims,t,off=entries['token_embd.weight'];entries['embedding0']=([2048,1],t,off);entries['embedding1']=([2048,1],t,off+8*144)
 queries=[];latents=[];rotkeys=[];inputs=[]
 for pos in range(2):
  x=tensor('embedding'+str(pos))[0];inputs.append(x.copy());x=norm(x,'attn_norm.weight',1e-5)
  q=norm(tensor(prefix+'attn_q_a.weight')@x,'attn_q_a_norm.weight',1e-6);q=(tensor(prefix+'attn_q_b.weight')@q).reshape(20,256)
  for h in range(20):q[h,192:]=rope(q[h,192:],pos)
  kv=tensor(prefix+'attn_kv_a_mqa.weight')@x;latents.append(norm(kv[:512],'attn_kv_a_norm.weight',1e-6));rotkeys.append(rope(kv[512:],pos));queries.append(q)
 traces={}
 for line in open(output):
  p,n,i,v=line.split();traces.setdefault((int(p),n),[]).append(float(v))
 keys=[];values=[]
 for h in range(20):
  kb=tensor(prefix+'attn_k_b.weight',h);vb=tensor(prefix+'attn_v_b.weight',h)
  keys.append([kb.T@z for z in latents]);values.append([vb@z for z in latents])
 for pos in range(2):
  scores=[];probs=[]; heads=[]
  for h in range(20):
   query=queries[pos][h]; score=np.array([(query[:192]@keys[h][t]+query[192:]@rotkeys[t])/16 for t in range(pos+1)]);p=np.exp(score-score.max());p/=sum(p);scores.extend(score);probs.extend(p);heads.extend(sum(p[t]*values[h][t] for t in range(pos+1)))
  out=tensor(prefix+'attn_output.weight')@np.array(heads)
  residual=inputs[pos]+out;ffn=norm(residual,'ffn_norm.weight',1e-5)
  def mlp(gate,up,down,e=None):
   g=tensor(prefix+gate,e)@ffn;u=tensor(prefix+up,e)@ffn;return tensor(prefix+down,e)@(g/(1+np.exp(-g))*u)
  if layer==0:feed=mlp('ffn_gate.weight','ffn_up.weight','ffn_down.weight')
  else:
   logits=tensor(prefix+'ffn_gate_inp.weight')@ffn;bias=tensor(prefix+'exp_probs_b.bias')[0];p=1/(1+np.exp(-logits));ids=np.argsort(-(p+bias),kind='stable')[:4];w=1.8*p[ids]/sum(p[ids]);feed=np.zeros(2048)
   for i,weight in zip(ids,w):feed+=weight*mlp('ffn_gate_exps.weight','ffn_up_exps.weight','ffn_down_exps.weight',int(i))
   feed+=mlp('ffn_gate_shexp.weight','ffn_up_shexp.weight','ffn_down_shexp.weight')
  final=residual+feed
  for name,ref in [('query',queries[pos].reshape(-1)),('latent',latents[pos]),('key',rotkeys[pos]),('scores',scores),('probs',probs),('attention',out),('residual',residual),('ffn',ffn),('feed',feed),('output',final)]:
   ref=np.array(ref);actual=np.array(traces[(pos,name)]);assert len(ref)==len(actual);err=np.max(abs(ref-actual));rel=np.linalg.norm(ref-actual)/(np.linalg.norm(ref)+1e-30);print(f'pos={pos} {name} max_abs={err:.9g} relative_l2={rel:.9g}');assert err<0.003 and rel<0.0002,(pos,name,err,rel)
 print(f'PASS independent expanded MLA and layer {layer} two positions')
