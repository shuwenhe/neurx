from pathlib import Path
import numpy as np,csv,json
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';d=p/'official_router_cross';rows=[];first=None
for i in range(40):
 a=np.load(d/f'official_layer_{i:02d}.npz');b=np.load(d/f'native_layer_{i:02d}.npz');ai=a['ids'];bi=b['ids'];pa=a['probabilities'];pb=b['probabilities'];same_set=np.array([set(x)==set(y) for x,y in zip(ai,bi)]);same_order=np.all(ai==bi,axis=1);order=np.argsort(pa,axis=1)[:,::-1];gap=pa[np.arange(len(pa)),order[:,7]]-pa[np.arange(len(pa)),order[:,8]];bad=np.flatnonzero(~same_set)
 if len(bad) and first is None:
  j=int(bad[0]);first={'layer':i,'token':j,'official_ids':ai[j].tolist(),'native_ids':bi[j].tolist(),'official_8_9_probability_gap':float(gap[j]),'official_top9_probabilities':pa[j,order[j,:9]].tolist(),'native_ids_on_same_official_language_model':True}
 rows.append(dict(layer=i,tokens=len(ai),expert_set_disagreements=int((~same_set).sum()),ordered_disagreements=int((~same_order).sum()),minimum_8_9_probability_gap=float(gap.min()),mean_8_9_probability_gap=float(gap.mean()),first_disagreement_token=int(bad[0]) if len(bad) else '',probability_max_abs=float(abs(pa-pb).max()),probability_relative_l2=float(np.linalg.norm(pa-pb)/np.linalg.norm(pa))))
with (p/'official_vision_router_difference.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
x=np.fromfile(d/'official_logits.f32',dtype='<f4');ref=np.fromfile(q/'official_full_trace/first_token_logits.f32',dtype='<f4');y=np.fromfile(d/'native_logits.f32',dtype='<f4');ref2=np.fromfile(q/'official_native_vision_final/first_token_logits.f32',dtype='<f4')
out={'scope':'official BF16 language model with official vs native visual embeddings; single image; router output probabilities not pre-softmax logits','first_expert_set_disagreement':first,'total_expert_set_disagreements':sum(r['expert_set_disagreements'] for r in rows),'total_token_layer_comparisons':sum(r['tokens'] for r in rows),'official_logits_equal_previous':bool(np.array_equal(x,ref)),'native_visual_logits_equal_previous':bool(np.array_equal(y,ref2)),'official_max_abs_vs_previous':float(abs(x-ref).max()),'native_visual_max_abs_vs_previous':float(abs(y-ref2).max())}
(p/'official_router_cross_summary.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
