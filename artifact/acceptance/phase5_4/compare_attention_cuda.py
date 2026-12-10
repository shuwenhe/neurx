from pathlib import Path
import numpy as np,torch,json
p=Path('/app/shuwen/neurx/artifact/acceptance/phase5_3_analysis/operator_trace');o=Path('/app/shuwen/neurx/artifact/acceptance/phase5_4');torch.set_num_threads(2)
a=np.fromfile(p/'native_attention_rope_output.f32',dtype=np.float32).reshape(220,3,16,72);q,k,v=torch.from_numpy(a).bfloat16().unbind(1);q=q.permute(1,0,2).unsqueeze(0);k=k.permute(1,0,2).unsqueeze(0);v=v.permute(1,0,2).unsqueeze(0);ref=torch.nn.functional.scaled_dot_product_attention(q,k,v).transpose(1,2).reshape(220,1152).float().numpy();cuda=np.fromfile(o/'attention_fp32_cuda.f32',dtype=np.float32).reshape(ref.shape);native=np.fromfile(p/'native_attention_av_output.f32',dtype=np.float32).reshape(ref.shape)
def compare(x):
 d=x.astype('f8')-ref.astype('f8');return {'max_abs':float(abs(d).max()),'mean_abs':float(abs(d).mean()),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(ref.astype('f8'))),'nan':int(np.isnan(x).sum()),'inf':int(np.isinf(x).sum())}
r={'fp32_cuda_vs_official_cpu':compare(cuda),'production_bf16_cuda_vs_official_cpu':compare(native),'scope':'fixed native RoPE output, layer 26 only; official CPU SDPA reference; excludes attention projection and remaining layers'};(o/'attention_fp32_cuda_comparison.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
