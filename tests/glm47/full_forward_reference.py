"""Independent vectorized scalar-formula check of real GGUF MoE, not an inference engine."""
import ast,mmap,os,re,sys
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np
path,output=sys.argv[1],sys.argv[2]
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
 layers={}; logits=[];actual_hidden=[]
 for line in open(output):
  item=line.split()
  if item[0]=='layer':layers.setdefault(int(item[1]),[]).append(float(item[3]))
  elif item[0]=='hidden':actual_hidden.append(float(item[2]))
  elif item[0]=='logit':logits.append(float(item[2]))
 assert len(layers)==47 and all(len(v)==2048 for v in layers.values()) and len(logits)==154880 and len(actual_hidden)==2048
 dims,t,off=entries['token_embd.weight'];entries['embedding_row']=([2048,1],t,off);embedding=tensor('embedding_row')[0]
 for layer in [0,1,23,46]:
  prefix=f'blk.{layer}.';x=embedding if layer==0 else np.array(layers[layer-1]);actual=np.array(layers[layer])
  def norm(v,name,eps):return v/np.sqrt(np.mean(v*v)+eps)*tensor(prefix+name)[0]
  normalized=norm(x,'attn_norm.weight',1e-5);kv=tensor(prefix+'attn_kv_a_mqa.weight')@normalized;latent=norm(kv[:512],'attn_kv_a_norm.weight',1e-6)
  dims,t,off=entries[prefix+'attn_v_b.weight'];entries['flattened_v']=([512,5120],t,off);attention=tensor(prefix+'attn_output.weight')@(tensor('flattened_v')@latent)
  residual=x+attention;ffn=norm(residual,'ffn_norm.weight',1e-5)
  def mlp(gate,up,down,e=None):
   g=tensor(prefix+gate,e)@ffn;u=tensor(prefix+up,e)@ffn;return tensor(prefix+down,e)@(g/(1+np.exp(-g))*u)
  if layer==0:feed=mlp('ffn_gate.weight','ffn_up.weight','ffn_down.weight')
  else:
   bias=tensor(prefix+'exp_probs_b.bias')[0];router=tensor(prefix+'ffn_gate_inp.weight')@ffn;p=1/(1+np.exp(-router));ids=np.argsort(-(p+bias),kind='stable')[:4];w=1.8*p[ids]/sum(p[ids]);feed=np.zeros(2048)
   for i,weight in zip(ids,w):feed+=weight*mlp('ffn_gate_exps.weight','ffn_up_exps.weight','ffn_down_exps.weight',int(i))
   feed+=mlp('ffn_gate_shexp.weight','ffn_up_shexp.weight','ffn_down_shexp.weight')
  reference=residual+feed;error=np.max(abs(actual-reference));rel=np.linalg.norm(actual-reference)/(np.linalg.norm(reference)+1e-30);print(f'layer={layer} max_abs={error:.9g} relative_l2={rel:.9g}');assert error<0.003 and rel<0.0002
 final=np.array(layers[46]);nw=tensor('output_norm.weight')[0];hidden=final/np.sqrt(np.mean(final*final)+1e-5)*nw;ah=np.array(actual_hidden);error=np.max(abs(ah-hidden));rel=np.linalg.norm(ah-hidden)/(np.linalg.norm(hidden)+1e-30);print(f'final_hidden max_abs={error:.9g} relative_l2={rel:.9g}');assert error<0.003 and rel<0.0002
 dims,t,off=entries['output.weight'];assert t==14;selected=[0,1,19,100,1024,154879,int(np.argmax(logits))];errors=[]
 for row in selected:
  entries['output_row']=([2048,1],t,off+row*8*210);reference=tensor('output_row')[0]@hidden;error=abs(reference-logits[row]);errors.append(error);print(f'logit={row} native={logits[row]:.9g} reference={reference:.9g} abs_error={error:.9g}')
 assert max(errors)<0.003;print('PASS full trace selected layers, final norm, sampled logits')
