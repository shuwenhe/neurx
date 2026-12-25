#!/usr/bin/env python3
import re,sys
from pathlib import Path
standalone,log,request=sys.argv[1:]
text=Path(standalone).read_text(encoding='utf-8')
expected=[int(x) for x in re.search(r'^generated_ids=(.*)$',text,re.M).group(1).split(',')]
entries=[(int(token),int(ms)) for token,ms in re.findall(rf'^request={int(request)} sample_token=(\d+) time_ms=(\d+)$',Path(log).read_text(),re.M)]
actual=[x for x,_ in entries]
assert actual==expected,(len(actual),len(expected))
print(f'PASS {len(actual)} server sampled token IDs exactly match standalone, EOS index {len(actual)-1}')
if len(entries)>1:
 seconds=(entries[-1][1]-entries[0][1])/1000
 print(f'sampled-token interval={seconds:.3f}s; {(len(entries)-1)/seconds:.6f} generated tokens/s over interval')
