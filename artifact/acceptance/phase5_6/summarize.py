"""Summarize the captured actual float32 and int32 payloads; never adjust tolerances."""
from pathlib import Path
import csv, hashlib, json, sys
import numpy as np
p=Path(__file__).resolve().parent
capture=p/(sys.argv[1] if len(sys.argv)>1 else 'capture'); ref=p/('official_vision_float_default' if capture.name=='final_capture' else 'official_vision')
records={}
for meta in sorted(capture.glob('*.json')):
    m=json.loads(meta.read_text()); typ={'float32':'<f4','int32':'<i4'}[m['dtype']]
    raw=meta.with_suffix('.f32' if m['dtype']=='float32' else '.i32')
    data=np.fromfile(raw,dtype=typ).reshape(m['shape']); x=data.astype(np.float64)
    m.update(sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),min=float(np.nanmin(x)),max=float(np.nanmax(x)),mean=float(np.nanmean(x)),std=float(np.nanstd(x)),nan=int(np.isnan(x).sum()),inf=int(np.isinf(x).sum()))
    records[meta.stem]=m
(p/('tensor_manifest_'+capture.name+'.json')).write_text(json.dumps(records,indent=2)+'\n')
rows=[]
for i in range(27):
    a=ref/f'layer_{i:02}.npy'; b=capture/f'vision_layer_{i}.f32'
    if not a.exists() or not b.exists(): continue
    x=np.load(a).astype(np.float64); y=np.fromfile(b,dtype='<f4').reshape(x.shape).astype(np.float64); d=y-x
    nx=np.linalg.norm(x); ny=np.linalg.norm(y)
    rows.append(dict(stage=f'layer_{i:02}',shape=str(list(x.shape)),max_abs=float(np.max(np.abs(d))),mean_abs=float(np.mean(np.abs(d))),rmse=float(np.sqrt(np.mean(d*d))),relative_l2=float(np.linalg.norm(d)/nx) if nx else None,cosine=float(np.vdot(x,y)/(nx*ny)) if nx and ny else None,reference_nonfinite=int((~np.isfinite(x)).sum()),native_nonfinite=int((~np.isfinite(y)).sum())))
a=ref/'merger.npy'; b=capture/'vision_merger.f32'
if a.exists() and b.exists():
    x=np.load(a).astype(np.float64); y=np.fromfile(b,dtype='<f4').reshape(x.shape).astype(np.float64); d=y-x; nx=np.linalg.norm(x); ny=np.linalg.norm(y)
    rows.append(dict(stage='merger',shape=str(list(x.shape)),max_abs=float(np.max(np.abs(d))),mean_abs=float(np.mean(np.abs(d))),rmse=float(np.sqrt(np.mean(d*d))),relative_l2=float(np.linalg.norm(d)/nx) if nx else None,cosine=float(np.vdot(x,y)/(nx*ny)) if nx and ny else None,reference_nonfinite=int((~np.isfinite(x)).sum()),native_nonfinite=int((~np.isfinite(y)).sum())))
if rows:
    with (p/('vision_layer_comparison_'+capture.name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print('captured',len(records),'compared',len(rows))
