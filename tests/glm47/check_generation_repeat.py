import sys

def read(path):
 d={}
 text=open(path,encoding='utf8').read()
 for line in text.splitlines():
  if '=' in line:
   k,v=line.rstrip('\n').split('=',1);d[k]=v
 if "\noutput=" in text:d["output"]=text.split("\noutput=",1)[1].split("\ntokenizer_ms=",1)[0]
 return d
long=read(sys.argv[1]);short=read(sys.argv[2]);assert long['prompt_ids']==short['prompt_ids'] and long['prompt']==short['prompt'] and long.get('system','')==short.get('system','');a=list(map(int,long['generated_ids'].split(',')));b=list(map(int,short['generated_ids'].split(',')));assert len(b)<=len(a) and a[:len(b)]==b,(a,b);
if len(a)==len(b):assert long['stop']==short['stop'] and long['output']==short['output']
print(f'PASS {len(b)} greedy generated token IDs match the longer run prefix; prompt tokens={len(long["prompt_ids"].split(","))}')
