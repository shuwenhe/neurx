from pathlib import Path
import csv,json
p=Path(__file__).resolve().parent
def dist(a,b):
 z=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  n=[i]+[0]*len(b)
  for j,y in enumerate(b,1):n[j]=min(n[j-1]+1,z[j]+1,z[j-1]+(x!=y))
  z=n
 return z[-1]
def load(f):return json.loads(f.read_text()) if f.exists() else []
o={x['case']:x for x in load(p/'ocr_official/results.json')};n={x['case']:x for x in load(p/'ocr_native_router_candidate/results.json')};rows=[]
for case in load(p/'ocr_cases/manifest.json'):
 a=o.get(case['case']);b=n.get(case['case']);ans=case['expected'];os=a['answer'] if a else None;ns=b['stdout_raw'].removesuffix('\n') if b else None
 rows.append(dict(case=case['case'],expected=ans,official_answer=os,native_answer=ns,official_ids=' '.join(map(str,a['token_ids'])) if a else 'NOT VERIFIED',native_ids=' '.join(map(str,b['token_ids'])) if b else 'NOT VERIFIED',token_agreement=a['token_ids']==b['token_ids'] if a and b else 'NOT VERIFIED',string_agreement=os==ns if a and b else 'NOT VERIFIED',official_semantic_correct=os.strip()==ans if a else 'NOT VERIFIED',native_semantic_correct=ns.strip()==ans if b else 'NOT VERIFIED',official_cer_raw=dist(ans,os)/len(ans) if a else 'NOT VERIFIED',native_cer_raw=dist(ans,ns)/len(ans) if b else 'NOT VERIFIED',official_cer_trimmed=dist(ans,os.strip())/len(ans) if a else 'NOT VERIFIED',native_cer_trimmed=dist(ans,ns.strip())/len(ans) if b else 'NOT VERIFIED',official_eos=a['eos'] if a else 'NOT VERIFIED',native_eos=b['eos'] if b else 'NOT VERIFIED',official_truncated=a['truncated'] if a else 'NOT VERIFIED',native_truncated=b['truncated'] if b else 'NOT VERIFIED',native_ttft_s=b['ttft_s'] if b else 'NOT VERIFIED'))
with (p/'ocr_router_candidate_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('official',len(o),'native',len(n),'paired',len(o.keys()&n.keys()))
