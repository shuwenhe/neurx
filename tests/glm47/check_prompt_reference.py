import sys
from jinja2 import Environment
from tokenizers import Tokenizer
out,template,reference=sys.argv[1:];d={}
for line in open(out,encoding='utf8'):
 if '=' in line:
  k,v=line.rstrip('\n').split('=',1);d[k]=v
messages=[]
if d.get('system'):messages.append({'role':'system','content':d['system']})
messages.append({'role':'user','content':d['prompt']})
rendered=Environment(trim_blocks=True,lstrip_blocks=True).from_string(open(template).read()).render(messages=messages,add_generation_prompt=True,enable_thinking=False)
assert d['serialized_prompt']==rendered,(repr(d['serialized_prompt']),repr(rendered))
expected=Tokenizer.from_file(reference).encode(rendered,add_special_tokens=False).ids;actual=list(map(int,d['prompt_ids'].split(',')));assert actual==expected,(actual,expected)
print(f'PASS exact chat serialization and all {len(actual)} prompt token IDs versus publisher tokenizer')
