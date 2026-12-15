#!/usr/bin/env python3
"""Summarize actual semantic results without dropping failed samples."""
import argparse
import csv
import json
import math
from pathlib import Path

def percentile(values, q):
    if not values:return None
    values=sorted(values);pos=(len(values)-1)*q;lo=math.floor(pos);hi=math.ceil(pos)
    return values[lo]+(values[hi]-values[lo])*(pos-lo)

def summarize(rows,results):
    n=len(rows)
    def rate(predicate):return sum(bool(predicate(r)) for r in rows)/n if n else None
    def group(prefix):
        selected=[r for r in rows if r['id'].startswith(prefix)]
        return sum(r['success'] for r in selected)/len(selected) if selected else None
    timing=[r['ttft_s'] for r in results if isinstance(r.get('ttft_s'),(int,float))]
    tps=[r['decode_tokens_per_s'] for r in results if isinstance(r.get('decode_tokens_per_s'),(int,float))]
    memory=[r['sampled_peak_process_gpu_mib'] for r in results if isinstance(r.get('sampled_peak_process_gpu_mib'),(int,float))]
    ocr=[r for r in rows if r.get('category')=='ocr']
    ocr_raw=sum(r.get('status')=='COMPLETE' and bool(r.get('raw_exact')) for r in ocr)/len(ocr) if ocr else None
    ocr_normal=sum(r.get('status')=='COMPLETE' and bool(r.get('normalized_match')) for r in ocr)/len(ocr) if ocr else None
    return {'color_accuracy':group('color_'),'geometry_accuracy':group('shape_'),'ocr_exact_match_rate':ocr_raw,'ocr_normalized_match_rate':ocr_normal,'special_resolution_accuracy':group('size_'),'eos_rate':rate(lambda r:r.get('finish_reason')=='eos'),'truncation_rate':rate(lambda r:r.get('status')=='TRUNCATED'),'empty_output_rate':rate(lambda r:not r.get('text','').strip()),'runtime_error_rate':rate(lambda r:r.get('status')=='ERROR'),'ttft_p50_s':percentile(timing,.5),'ttft_p95_s':percentile(timing,.95),'decode_tps_mean':sum(tps)/len(tps) if tps else None,'sampled_peak_process_gpu_mib':max(memory) if memory else None,'timing_sample_count':len(timing)}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run',type=Path);args=parser.parse_args();run=args.run
    summary=json.loads((run/'summary.json').read_text());results=json.loads((run/'results.json').read_text());summary['metrics']=summarize(summary['rows'],results)
    (run/'summary.json.tmp').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');(run/'summary.json.tmp').replace(run/'summary.json')
    (run/'failures.json').write_text(json.dumps([row for row in summary['rows'] if not row['success']],ensure_ascii=False,indent=2)+'\n')
    fields=['id','exit','finish_reason','generated_tokens','ttft_s','decode_tokens_per_s','wall_seconds','sampled_peak_process_gpu_mib','sampled_peak_device_gpu_mib','sampled_peak_rss_kib']
    with (run/'performance.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(results)
    (run/'environment.json').write_text((run/'run_metadata.json').read_text())
if __name__=='__main__':main()
