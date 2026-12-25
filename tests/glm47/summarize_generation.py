import re,statistics,sys
s=open(sys.argv[1]).read()
for phase in ('prefill','decode'):
 vals=[float(x) for x in re.findall(r'^'+phase+r' index=\d+ token=\d+ ms=([0-9.]+)',s,re.M)]
 if vals:print(f'{phase}: count={len(vals)} total_ms={sum(vals):.3f} mean_ms={statistics.mean(vals):.3f} rate_forward_per_second={1000/statistics.mean(vals):.6f}')
for line in s.splitlines():
 if line.startswith(('initialization_ms=','elapsed_s=')):print(line)
