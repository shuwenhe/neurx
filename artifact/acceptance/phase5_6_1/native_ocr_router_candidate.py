import json,time,subprocess,re
from pathlib import Path
p=Path(__file__).resolve().parent;root=p.parents[2];out=p/'ocr_native_router_candidate';out.mkdir(exist_ok=False);rows=[]
for case in json.loads((p/'ocr_cases/manifest.json').read_text()):
 while True:
  f=p/'ocr_official/results.json'
  try: official=json.loads(f.read_text()) if f.exists() else []
  except json.JSONDecodeError: official=[]
  if any(x['case']==case['case'] for x in official):break
  if (p/'official_ocr_suite.exit.txt').exists():raise RuntimeError('official suite finished before '+case['case'])
  time.sleep(10)
 prompt='Read the text exactly as shown in the image. Output only the text.';start=time.monotonic();cmd=[str(p/'router_cpu_topk_token_trace'),'--native-image','/app/shuwen/model/Qwen3.6-35B-A3B',case['path'],'8','65536'];r=subprocess.run(cmd,cwd=root,input=prompt+'\n',text=True,capture_output=True);m=re.search(r'generated_tokens=(\d+).*ttft_s=([\d.]+).*decode_tokens_per_s=([\d.]+)',r.stderr);trace=[{'step':int(i),'id':int(t),'eos':bool(int(e))} for i,t,e in re.findall(r'token_trace_step=(\d+) id=(\d+) eos=(\d+)',r.stderr)];eos=any(t['eos'] for t in trace)
 row={**case,'prompt':prompt,'stdout_raw':r.stdout,'stderr':r.stderr,'exit':r.returncode,'generated_tokens':int(m.group(1)) if m else None,'trace':trace,'token_ids':[t['id'] for t in trace],'eos':eos,'truncated':not eos and len(trace)==8,'ttft_s':float(m.group(2)) if m else None,'decode_tokens_per_s':float(m.group(3)) if m else None,'seconds':time.monotonic()-start};rows.append(row);(out/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n');print(json.dumps(row,ensure_ascii=False),flush=True)
