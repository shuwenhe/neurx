from pathlib import Path
import csv,json,itertools,numpy as np
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6'
def write(name,rows):
 with (p/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def metrics(a,b):
 a=a.astype('float64');b=b.astype('float64');d=b-a;idx=np.unravel_index(np.argmax(abs(d)),d.shape)
 return dict(max_abs=float(abs(d).max()),mean_abs=float(abs(d).mean()),relative_l2=float(np.linalg.norm(d)/np.linalg.norm(a)),cosine=float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),rmse=float(np.sqrt(np.mean(d*d))),worst_token=int(idx[-2]),worst_channel=int(idx[-1]),reference_nonfinite=int((~np.isfinite(a)).sum()),native_nonfinite=int((~np.isfinite(b)).sum()))
rows=[]
for i in range(27):
 a=np.load(q/'official_vision_float_default'/f'layer_{i:02d}.npy').reshape(220,1152);b=np.fromfile(q/'postfix_low'/f'vision_layer_{i}.f32',dtype='<f4').reshape(a.shape);rows.append(dict(layer=i,comparison='native(native input) vs official(official input)',**metrics(a,b)))
write('vision_layer_end_to_end.csv',rows)
rows=[]
for i in range(40):
 a=np.load(q/'official_full_trace'/f'language_layer_{i:02d}.npy').reshape(79,2048);b=np.concatenate([np.fromfile(q/'final_capture'/f'language_layer_{i}_chunk_{offset}.f32',dtype='<f4').reshape(-1,2048) for offset in (0,64)]);rows.append(dict(layer=i,comparison='native BF16 checkpoint vs official BF16, different vision inputs',**metrics(a,b)))
write('language_layer_error_matrix.csv',rows)
paths={'A':q/'official_full_trace/first_token_logits.f32','B':q/'official_native_vision_final/first_token_logits.f32','C':q/'final_cross_native/logits_official_visual.f32','D':q/'final_cross_native/logits_native_visual.f32'}
v={k:np.fromfile(f,dtype='<f4').astype('float64') for k,f in paths.items()}
def soft(x):
 x=x-x.max();e=np.exp(x);return e/e.sum()
rows=[]
for (ka,a),(kb,b) in itertools.combinations(v.items(),2):
 pa,pb=soft(a),soft(b);mid=(pa+pb)/2;topa=np.argsort(a)[-10:][::-1];topb=np.argsort(b)[-10:][::-1]
 rows.append(dict(pair=ka+kb,raw_relative_l2=float(np.linalg.norm(b-a)/np.linalg.norm(a)),centered_relative_l2=float(np.linalg.norm((b-b.mean())-(a-a.mean()))/np.linalg.norm(a-a.mean())),cosine=float(a@b/(np.linalg.norm(a)*np.linalg.norm(b))),kl_a_b=float(np.sum(pa*(np.log(pa)-np.log(pb)))),js=float((np.sum(pa*np.log(pa/mid))+np.sum(pb*np.log(pb/mid)))/2),top1_a=int(topa[0]),top1_b=int(topb[0]),top1_probability_a=float(pa[topa[0]]),top1_probability_b=float(pb[topb[0]]),margin_a=float(a[topa[0]]-a[topa[1]]),margin_b=float(b[topb[0]]-b[topb[1]]),top10_a=' '.join(map(str,topa)),top10_b=' '.join(map(str,topb)),blue_space_logit_a=float(a[54018]),blue_logit_a=float(a[62158]),blue_space_probability_a=float(pa[54018]),blue_probability_a=float(pa[62158]),blue_space_logit_b=float(b[54018]),blue_logit_b=float(b[62158]),blue_space_probability_b=float(pb[54018]),blue_probability_b=float(pb[62158])))
write('cross_logits_matrix.csv',rows)
print('wrote 27 vision, 40 language and six logits comparisons')
