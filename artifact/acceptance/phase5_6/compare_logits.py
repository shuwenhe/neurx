import json
from pathlib import Path
import numpy as np
p=Path(__file__).resolve().parent
a=np.fromfile(p/'official_full/first_token_logits.f32',dtype='<f4').astype(np.float64); b=np.fromfile(p/'capture/first_token_logits.f32',dtype='<f4').astype(np.float64)
assert a.shape==b.shape and np.isfinite(a).all() and np.isfinite(b).all()
def sm(x):
 z=np.exp(x-x.max()); return z/z.sum()
pa,pb=sm(a),sm(b); ia=np.argsort(-a); ib=np.argsort(-b); d=b-a
r={'n':len(a),'max_abs':float(abs(d).max()),'mean_abs':float(abs(d).mean()),'rmse':float(np.sqrt((d*d).mean())),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(a)),'cosine':float(a@b/(np.linalg.norm(a)*np.linalg.norm(b))),'official_nonfinite':int((~np.isfinite(a)).sum()),'native_nonfinite':int((~np.isfinite(b)).sum()),'top1_agreement':bool(ia[0]==ib[0]),'official_top10':ia[:10].tolist(),'native_top10':ib[:10].tolist(),'top5_overlap':len(set(ia[:5])&set(ib[:5])),'top10_overlap':len(set(ia[:10])&set(ib[:10])),'kl_official_to_native':float(np.sum(pa*(np.log(pa)-np.log(pb)))),'official_top1_top2_margin':float(a[ia[0]]-a[ia[1]]),'native_top1_top2_margin':float(b[ib[0]]-b[ib[1]])}
(p/'first_token_comparison.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
