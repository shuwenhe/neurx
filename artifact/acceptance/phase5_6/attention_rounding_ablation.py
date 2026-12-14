from pathlib import Path
import json,numpy as np,torch
p=Path(__file__).resolve().parent;torch.set_num_threads(2)
x=np.fromfile(p/'native_attention_ops/rope_output.f32',dtype='<f4').reshape(220,3,16,72);q,k,v=torch.from_numpy(x.copy()).bfloat16().unbind(1);q=q.permute(1,0,2).float();k=k.permute(1,0,2).float();v=v.permute(1,0,2).float();scale=72**-0.5
ref=torch.from_numpy(np.fromfile(p/'native_attention_ops/official_sdpa_same_input.f32',dtype='<f4').reshape(220,1152)).float();native=torch.from_numpy(np.fromfile(p/'native_attention_ops/av_output.f32',dtype='<f4').reshape(220,1152)).float();dot=q@k.transpose(-1,-2)
def calc(round_score,round_prob):
 score=dot.bfloat16().float()*scale if round_score else dot*scale
 if round_score: score=score.bfloat16().float()
 prob=score.softmax(dim=-1)
 if round_prob: prob=prob.bfloat16().float()
 return (prob@v).transpose(0,1).reshape(220,1152).bfloat16().float()
def metric(a,b):
 d=(a-b).double();return {'max_abs':float(d.abs().max()),'mean_abs':float(d.abs().mean()),'relative_l2':float(torch.linalg.vector_norm(d)/torch.linalg.vector_norm(b.double())),'rmse':float((d*d).mean().sqrt())}
r={}
for name,s,pr in [('score_and_prob_bf16',True,True),('score_bf16',True,False),('prob_bf16',False,True),('intermediate_fp32',False,False)]:
 y=calc(s,pr);r[name]={'vs_sdpa':metric(y,ref),'vs_native':metric(y,native)}
r['native_vs_sdpa']=metric(native,ref)
(p/'attention_rounding_ablation.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
