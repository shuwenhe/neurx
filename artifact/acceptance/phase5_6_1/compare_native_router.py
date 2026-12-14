from pathlib import Path
import numpy as np,csv,json,hashlib
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';d=p/'moe_probe_routes';off=p/'official_router_cross';rows=[];first=None
for i in range(40):
 of=np.load(off/f'native_layer_{i:02d}.npz');ii=np.concatenate([np.fromfile(d/f'call_{j}_indices.i32',dtype='<i4').reshape(-1,8) for j in (i,40+i)]);lp=np.concatenate([np.fromfile(d/f'call_{j}_logits.f32',dtype='<f4').reshape(-1,256) for j in (i,40+i)]);probs=np.concatenate([np.fromfile(d/f'call_{j}_probabilities.f32',dtype='<f4').reshape(-1,256) for j in (i,40+i)]);oids=of['ids'];op=of['probabilities'];assert len(ii)==len(oids)==79
 eq=np.array([set(x)==set(y) for x,y in zip(oids,ii)]);bad=np.flatnonzero(~eq);order=np.argsort(op,axis=1)[:,::-1];gap=op[np.arange(79),order[:,7]]-op[np.arange(79),order[:,8]]
 if len(bad) and first is None:
  j=int(bad[0]);first={'layer':i,'token':j,'official_ids':oids[j].tolist(),'native_ids':ii[j].tolist(),'official_8_9_probability_gap':float(gap[j])}
 rows.append(dict(layer=i,token_count=79,expert_set_disagreements=int((~eq).sum()),ordered_disagreements=int((oids!=ii).any(axis=1).sum()),first_disagreement_token=int(bad[0]) if len(bad) else '',probabilities_relative_l2=float(np.linalg.norm(probs-op)/np.linalg.norm(op)),native_router_logits_sha256=hashlib.sha256(lp.tobytes()).hexdigest()))
with (p/'native_official_router_difference.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
a=np.fromfile(p/'moe_probe_capture/first_token_logits.f32',dtype='<f4');b=np.fromfile(q/'final_capture/first_token_logits.f32',dtype='<f4');res={'scope':'same native visual embeddings; official BF16 LM vs native LM using BF16 checkpoint experts, two prefill chunks; prior layers differ','first_set_disagreement':first,'total_set_disagreements':sum(x['expert_set_disagreements'] for x in rows),'total_positions':3160,'probe_logits_equal_production':bool(np.array_equal(a,b)),'probe_logits_max_abs':float(np.max(abs(a-b)))};(p/'native_router_summary.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res,indent=2))
