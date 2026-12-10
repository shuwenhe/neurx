from pathlib import Path
import numpy as np, torch, json, hashlib
p=Path('/app/shuwen/neurx/artifact/acceptance/phase5_3_analysis/operator_trace'); out=Path('/app/shuwen/neurx/artifact/acceptance/phase5_4');torch.set_num_threads(2)
r=np.fromfile(p/'native_attention_rope_output.f32',dtype=np.float32).reshape(220,3,16,72);q,k,v=torch.from_numpy(r).to(torch.bfloat16).unbind(1);q=q.permute(1,0,2).unsqueeze(0);k=k.permute(1,0,2).unsqueeze(0);v=v.permute(1,0,2).unsqueeze(0)
ref=torch.nn.functional.scaled_dot_product_attention(q,k,v).transpose(1,2).reshape(220,1152).float().numpy()
fp=(torch.softmax((q.float()@k.float().transpose(-1,-2))/(72**0.5),dim=-1)@v.float()).to(torch.bfloat16).transpose(1,2).reshape(220,1152).float().numpy()
native=np.fromfile(p/'native_attention_av_output.f32',dtype=np.float32).reshape(220,1152)
def metrics(x):
 d=x.astype('f8')-ref.astype('f8');return {'max_abs':float(abs(d).max()),'mean_abs':float(abs(d).mean()),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(ref.astype('f8')))}
r={'scope':'single fixed layer 26 input, CPU FP32 diagnostic, not a CUDA kernel or end-to-end test','native_vs_official':metrics(native),'fp32_cpu_vs_official':metrics(fp),'input_sha256':hashlib.sha256((p/'native_attention_rope_output.f32').read_bytes()).hexdigest()}; (out/'attention_fp32_cpu.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
