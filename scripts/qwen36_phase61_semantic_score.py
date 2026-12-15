#!/usr/bin/env python3
"""Score explicitly supplied semantic outputs; never run or substitute inference.

Result text must exclude any CLI transport newline. Only exit 0 plus an observed
EOS is a completed successful generation; truncated/missing/errors remain visible.
"""
import argparse
from collections import Counter
import importlib.util
import json
import re
from pathlib import Path

def distance(a,b):
    previous=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        current=[i]
        for j,y in enumerate(b,1):
            current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(x!=y)))
        previous=current
    return previous[-1]

def normalize(value):
    return value.strip().casefold()

def score(manifest, results, dataset='full_60'):
    samples=manifest['samples']; ids=[x['id'] for x in samples]
    if dataset not in {'full_60','synthetic_35','real_25'}:raise ValueError('unknown dataset profile')
    if dataset!='full_60':
        spec=importlib.util.spec_from_file_location('semantic_run',Path(__file__).with_name('qwen36_phase61_semantic_run.py'))
        runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner);runner.validate_manifest(manifest,dataset)
    if len(ids)!=len(set(ids)):raise ValueError('duplicate sample id')
    if dataset=='full_60' and manifest.get('status')=='COMPLETE':
        counts={'geometry':10,'ocr':15,'real_objects':15,'complex_scenes':10,'special_size':10}
        hashes=[row.get('sha256') for row in samples]
        if Counter(row.get('category') for row in samples)!=counts:raise ValueError('invalid complete dataset categories')
        if any(not isinstance(h,str) or not re.fullmatch(r'[0-9a-f]{64}',h) for h in hashes) or len(set(hashes))!=60:raise ValueError('invalid or duplicate image hashes')
    allowed_rules={'strip and casefold','strip and casefold; report exact match separately'}
    if any(row.get('normalization') not in allowed_rules for row in samples):raise ValueError('unsupported normalization rule')
    index={}
    for r in results:
        key=r['id']
        if key not in ids:raise ValueError('unknown result id: '+key)
        if key in index:raise ValueError('duplicate result id: '+key)
        index[key]=r
    rows=[]; categories={}
    for sample in samples:
        key=sample['id']; category=sample['category']; expected=sample['expected']; result=index.get(key)
        group=categories.setdefault(category,Counter());group['total']+=1
        row={'id':key,'category':category,'expected':expected}
        if result is None:
            row.update(status='MISSING',success=False,raw_exact=False,normalized_match=False,cer=None,wer=None);group['missing']+=1
        else:
            text=result.get('text',''); reason=result.get('finish_reason'); code=result.get('exit')
            if not isinstance(text,str):raise ValueError('text must be a string')
            status='ERROR' if code!=0 or result.get('stdout_hex_on_decode_error') is not None else 'COMPLETE' if reason=='eos' else 'TRUNCATED' if reason=='truncated' else 'NOT_VERIFIED'
            accepted=sample.get('acceptable_answers',[expected]);raw=text in accepted;norm=normalize(text) in [normalize(a) for a in accepted];success=status=='COMPLETE' and norm
            cer=wer=None
            if category=='ocr' and expected:
                target=normalize(expected); actual=normalize(text);cer=distance(target,actual)/len(target)
                if target.isascii():
                    words=target.split();wer=distance(words,actual.split())/len(words) if words else None
            row.update(status=status,finish_reason=reason,exit=code,text=text,success=success,raw_exact=raw,normalized_match=norm,cer=cer,wer=wer)
            group[status.lower()]+=1;group['success']+=int(success);group['strict_success']+=int(status=='COMPLETE' and raw)
        rows.append(row)
    missing=sum(r['status']=='MISSING' for r in rows); truncated=sum(r['status']=='TRUNCATED' for r in rows)
    complete_dataset=(manifest.get('status')=='COMPLETE' and len(samples)==60) if dataset=='full_60' else True
    unresolved=any(r['status'] in ('MISSING','NOT_VERIFIED') for r in rows)
    correct=sum(r['success'] for r in rows)
    strict=sum(r['status']=='COMPLETE' and r['raw_exact'] for r in rows)
    ocr=[r for r in rows if r['category']=='ocr' and r['status']=='COMPLETE']
    chars=sum(len(normalize(r['expected'])) for r in ocr)
    char_errors=sum(distance(normalize(r['expected']),normalize(r['text'])) for r in ocr)
    word_rows=[r for r in ocr if normalize(r['expected']).isascii() and normalize(r['expected']).split()]
    words=sum(len(normalize(r['expected']).split()) for r in word_rows)
    word_errors=sum(distance(normalize(r['expected']).split(),normalize(r['text']).split()) for r in word_rows)
    ready=complete_dataset and not unresolved and bool(rows)
    category_summary={}
    for name,group in categories.items():
        resolved=not group['missing'] and not group['not_verified']
        category_summary[name]={**dict(group),'accuracy':group['success']/group['total'] if resolved else None,'strict_accuracy':group['strict_success']/group['total'] if resolved else None}
    return {'dataset':dataset,'status':'INCOMPLETE_DATASET' if not complete_dataset else 'INCOMPLETE_RESULTS' if unresolved else 'SCORED','total':len(rows),'missing':missing,'truncated':truncated,'empty_output':sum(r['status']!='MISSING' and not r.get('text','').strip() for r in rows),'runtime_errors':sum(r['status']=='ERROR' for r in rows),'scored_correct':correct,'strict_correct':strict,'overall_accuracy':correct/len(rows) if ready else None,'strict_accuracy':strict/len(rows) if ready else None,'ocr':{'completed':len(ocr),'raw_exact':sum(r['raw_exact'] for r in ocr),'normalized_exact':sum(r['normalized_match'] for r in ocr),'cer':char_errors/chars if chars else None,'wer':word_errors/words if words else None,'wer_completed':len(word_rows)},'categories':category_summary,'rows':rows}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('manifest',type=Path);parser.add_argument('results',type=Path);parser.add_argument('output',type=Path);parser.add_argument('--dataset',choices=['full_60','synthetic_35','real_25'],default='full_60');args=parser.parse_args()
    if args.output.exists():raise SystemExit('refusing to overwrite output')
    data=score(json.loads(args.manifest.read_text()),json.loads(args.results.read_text()),args.dataset);args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
