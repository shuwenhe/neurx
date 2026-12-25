import subprocess,sys
from jinja2 import Environment
raw=open(sys.argv[1]).read();j=Environment(trim_blocks=True,lstrip_blocks=True).from_string(raw)
cases=[[('system','请用中文在80字以内回答。'),('user','请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。')],[('user','请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。')],[('user','你好')],[('system','简洁'),('user','你好'),('assistant','<think>思考</think>回答'),('user','再说一次')],[('assistant','<think>思考</think>回答')],[('user','查一下'),('tool','42'),('tool','43')],[('user','abc'),('assistant','答复')]]
for msgs in cases:
 for think in (False,True):
  expected=j.render(messages=[dict(role=r,content=c) for r,c in msgs],add_generation_prompt=True,enable_thinking=think)
  actual=subprocess.run(['/tmp/neurx_glm47_chat','1' if think else '0',*[r+':'+c for r,c in msgs]],text=True,capture_output=True,check=True).stdout
  assert actual==expected,(msgs,repr(actual),repr(expected))
print('PASS 14 text-only chat template fixtures versus checkpoint Jinja')
