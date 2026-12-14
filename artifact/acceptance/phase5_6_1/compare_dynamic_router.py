from pathlib import Path
import numpy as np,json
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';a=np.fromfile(q/'official_full_trace/first_token_logits.f32',dtype='<f4').astype('float64');b=np.fromfile(q/'final_capture/first_token_logits.f32',dtype='<f4').astype('float64');c=np.fromfile(p/'router_cpu_topk_capture/first_token_logits.f32',dtype='<f4').astype('float64')
def cmp(x,y):
 ex=np.exp(x-x.max());ex/=ex.sum();ey=np.exp(y-y.max());ey/=ey.sum();ix=np.argsort(x)[-10:][::-1];iy=np.argsort(y)[-10:][::-1];return {'relative_l2':float(np.linalg.norm(y-x)/np.linalg.norm(x)),'max_abs':float(abs(y-x).max()),'mean_abs':float(abs(y-x).mean()),'kl':float(np.sum(ex*(np.log(ex)-np.log(ey)))),'top1_ids':[int(ix[0]),int(iy[0])],'top5_overlap':len(set(ix[:5])&set(iy[:5])),'top10_overlap':len(set(ix)&set(iy))}
r={'scope':'one text card; isolated native dynamic CPU nth_element topk candidate vs production, official CPU BF16 reference','official_vs_baseline':cmp(a,b),'official_vs_candidate':cmp(a,c),'baseline_vs_candidate':cmp(b,c)};(p/'dynamic_router_comparison.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
