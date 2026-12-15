#!/usr/bin/env python3
"""Run a frozen manifest through native image CLI; never overwrite prior results."""
import argparse
from collections import Counter
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from PIL import Image

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def run_sample(binary,model,image,sample,telemetry=True):
    image=Path(image)
    if sha(image)!=sample['sha256']:raise ValueError('fixture SHA256 mismatch: '+str(image))
    command=[str(binary),'--native-image',str(model),str(image),str(sample['max_new_tokens']),str(sample['max_pixels'])]
    begin=time.monotonic();start=datetime.datetime.now().astimezone().isoformat();peak_gpu=None;peak_device=None;peak_rss=None
    with tempfile.TemporaryFile() as stdout,tempfile.TemporaryFile() as stderr:
        process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=stdout,stderr=stderr)
        try:
            process.stdin.write((sample['prompt']+'\n').encode('utf-8'));process.stdin.close()
        except BrokenPipeError:pass
        while process.poll() is None:
            if telemetry:
                try:
                    info=Path(f'/proc/{process.pid}/status').read_text()
                    match=re.search(r'^VmRSS:\s+(\d+)',info,re.M)
                    if match:peak_rss=max(peak_rss or 0,int(match.group(1)))
                except OSError:pass
                try:
                    q=subprocess.run(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
                    for line in q.stdout.splitlines():
                        try:
                            pid,mem=map(int,line.split(','))
                            if pid==process.pid:peak_gpu=max(peak_gpu or 0,mem)
                        except ValueError:pass
                    q=subprocess.run(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],capture_output=True,text=True)
                    try:peak_device=max(peak_device or 0,int(q.stdout.splitlines()[0]))
                    except (IndexError,ValueError):pass
                except OSError:
                    pass  # Telemetry may be unavailable; still wait for the child.
            time.sleep(1 if telemetry else 0.01)
        stdout.seek(0);raw=stdout.read();stderr.seek(0);err=stderr.read().decode('utf-8','replace')
    decoded=True
    try:out=raw.decode('utf-8')
    except UnicodeDecodeError:decoded=False;out=''
    text=out[:-1] if out.endswith('\n') else out
    def field(name,pattern):
        found=re.findall(r'\b'+re.escape(name)+r'=('+pattern+r')',err)
        return found[-1] if len(found)==1 else None
    reason=field('finish_reason',r'eos|truncated');tokens=field('generated_tokens',r'\d+');ttft=field('ttft_s',r'[0-9.eE+-]+');tps=field('decode_tokens_per_s',r'[0-9.eE+-]+')
    return {'id':sample['id'],'image':str(image),'image_sha256':sample['sha256'],'image_dimensions':sample.get('dimensions'),'prompt':sample['prompt'],'command':command,'pid':process.pid,'start':start,'end':datetime.datetime.now().astimezone().isoformat(),'wall_seconds':time.monotonic()-begin,'exit':process.returncode,'stdout_raw':out if decoded else None,'stdout_hex_on_decode_error':None if decoded else raw.hex(),'stderr':err,'text':text,'finish_reason':reason if decoded else None,'generated_tokens':int(tokens) if tokens is not None else None,'ttft_s':float(ttft) if ttft is not None else None,'decode_tokens_per_s':float(tps) if tps is not None else None,'sampled_peak_process_gpu_mib':peak_gpu,'sampled_peak_device_gpu_mib':peak_device,'sampled_peak_rss_kib':peak_rss}

def command_output(command):
    try:
        run=subprocess.run(command,capture_output=True,text=True,check=True)
        return run.stdout.strip()
    except (OSError,subprocess.CalledProcessError):
        return None

def prepare_output(output, metadata, resume):
    if not resume:
        output.mkdir(parents=True,exist_ok=False)
        (output/'run_metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
        return
    original=json.loads((output/'run_metadata.json').read_text())
    for key in ('dataset','manifest_sha256','binary_sha256','model_config_sha256','model_path','model_index_sha256'):
        if original.get(key)!=metadata.get(key):raise ValueError('resume metadata mismatch: '+key)

def validate_manifest(manifest, dataset='full_60'):
    samples=manifest.get('samples',[])
    profiles={'full_60':({'geometry':10,'ocr':15,'real_objects':15,'complex_scenes':10,'special_size':10},'COMPLETE'),
              'synthetic_35':({'geometry':10,'ocr':15,'special_size':10},'INCOMPLETE'),
              'real_25':({'real_objects':15,'complex_scenes':10},'COMPLETE')}
    if dataset not in profiles:raise ValueError('unknown dataset profile')
    counts,status=profiles[dataset];size=sum(counts.values())
    if manifest.get('status')!=status or len(samples)!=size or Counter(row.get('category') for row in samples)!=counts:
        raise ValueError('requires complete 60-sample manifest with all required categories' if dataset=='full_60' else 'invalid '+dataset+' manifest')
    ids=[row.get('id','') for row in samples]; hashes=[row.get('sha256','') for row in samples]
    if len(set(ids))!=size or any(not re.fullmatch(r'[A-Za-z0-9_-]+',x) for x in ids):raise ValueError('invalid or duplicate sample IDs')
    if len(set(hashes))!=size or any(not re.fullmatch(r'[0-9a-f]{64}',x) for x in hashes):raise ValueError('invalid or duplicate image hashes')
    for row in samples:
        image=row.get('image','');dimensions=row.get('dimensions',[])
        if not image or Path(image).name!=image:raise ValueError('image path must be a filename')
        if len(dimensions)!=2 or any(not isinstance(x,int) or x<=0 for x in dimensions):raise ValueError('invalid image dimensions')
        if not row.get('prompt') or not row.get('expected') or not row.get('acceptable_answers') or not row.get('normalization'):raise ValueError('missing frozen scoring fields')
        if row['normalization'] not in {'strip and casefold','strip and casefold; report exact match separately'}:raise ValueError('unsupported normalization rule')
        if row.get('decoding')!='greedy' or not isinstance(row.get('max_pixels'),int) or row['max_pixels']<=0 or not isinstance(row.get('max_new_tokens'),int) or row['max_new_tokens']<=0:raise ValueError('invalid generation parameters')
    return samples

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('manifest',type=Path);parser.add_argument('binary',type=Path);parser.add_argument('model',type=Path);parser.add_argument('output',type=Path);parser.add_argument('--dataset',choices=['full_60','synthetic_35','real_25'],default='full_60');parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    manifest=json.loads(args.manifest.read_text());samples=validate_manifest(manifest,args.dataset)
    for row in samples:
        if Path(row['image']).name!=row['image']:raise ValueError('image path must be a filename')
        if sha(args.manifest.parent/row['image'])!=row['sha256']:raise ValueError('fixture hash mismatch: '+row['id'])
        with Image.open(args.manifest.parent/row['image']) as image:
            if list(image.size)!=row['dimensions']:raise ValueError('fixture dimensions mismatch: '+row['id'])
    index=args.model/'model.safetensors.index.json'
    metadata={'dataset':args.dataset,'manifest_sha256':sha(args.manifest),'binary_sha256':sha(args.binary),'model_config_sha256':sha(args.model/'config.json'),'model_index_sha256':sha(index) if index.exists() else None,'model_path':str(args.model.resolve()),'git_head':command_output(['git','rev-parse','HEAD']),'git_status':command_output(['git','status','--short']),'nvcc_version':command_output(['nvcc','--version']),'gpu_driver':command_output(['nvidia-smi','--query-gpu=name,driver_version,memory.total','--format=csv,noheader']),'manifest_status':manifest.get('status'),'official_reference':'NOT RUN','build_command':'NOT RECORDED BY RUNNER'}
    prepare_output(args.output,metadata,args.resume)
    results=[]
    for row in samples:
        path=args.output/(row['id']+'.json')
        if path.exists():
            if not args.resume:raise FileExistsError(path)
            result=json.loads(path.read_text())
            if result.get('id')!=row['id'] or result.get('image_sha256')!=row['sha256']:raise ValueError('resume result mismatch: '+row['id'])
        else:
            try:result=run_sample(args.binary,args.model,args.manifest.parent/row['image'],row)
            except Exception as error:result={'id':row['id'],'image_sha256':row['sha256'],'exit':-1,'text':'','finish_reason':None,'runner_error':repr(error)}
            temp=args.output/(row['id']+'.json.tmp');temp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');temp.replace(path)
        results.append(result)
        partial=args.output/'results.jsonl.tmp'
        partial.write_text(''.join(json.dumps(item,ensure_ascii=False)+'\n' for item in results));partial.replace(args.output/'results.jsonl')
        print(row['id'],result['exit'],result.get('finish_reason'),flush=True)
        if len(results)%5==0:print('progress',len(results),'/',len(samples),flush=True)
    (args.output/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
