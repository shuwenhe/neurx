import sys

def read(path):
 d={}
 for line in open(path,encoding='utf8'):
  if '=' in line:
   k,v=line.rstrip('\n').split('=',1);d[k]=v
 return d
long=read(sys.argv[1]);short=read(sys.argv[2]);assert long['prompt_ids']==short['prompt_ids'];a=list(map(int,long['generated_ids'].split(',')));b=list(map(int,short['generated_ids'].split(',')));assert len(b)<=len(a) and a[:len(b)]==b,(a,b);print(f'PASS {len(b)} greedy generated token IDs match the longer run prefix; prompt tokens={len(long["prompt_ids"].split(","))}')
