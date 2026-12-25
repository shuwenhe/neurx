import subprocess,sys
from tokenizers import Tokenizer
model,reference=sys.argv[1:];tok=Tokenizer.from_file(reference)
cases=['','[gMASK]<sop><|system|>请用中文在80字以内回答。<|user|>请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。<|assistant|></think>','[gMASK]<sop><|user|>请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。<|assistant|></think>','你好，世界！','请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。','English 123 hello世界\n下一行','<|user|>你好<|assistant|><think>','空 格\t与\n标点？！🙂','中文 and English 123! '*80,'<|code_prefix|>内容<|image|><|user|>测试']
cases += ['1 12 123 1234 ９９９９', '    空白\n\n下一行', 'café cafe\u0301 中文🙂', 'العربية русский 日本語', "we're THEY'VE she's 你好", '<|code_prefix|>代码<|code_suffix|>', '空格\u00a0制表\t末尾  ']
for text in cases:
 expected=tok.encode(text,add_special_tokens=False).ids
 p=subprocess.run(['/tmp/neurx_glm47_tokenizer',model,'encode',text],text=True,capture_output=True,check=True);actual=list(map(int,p.stdout.split(','))) if p.stdout else []
 assert actual==expected,(text[:40],actual,expected)
 p=subprocess.run(['/tmp/neurx_glm47_tokenizer',model,'decode',','.join(map(str,actual))],text=True,capture_output=True,check=True)
 assert p.stdout==tok.decode(expected,skip_special_tokens=False),(repr(text),repr(p.stdout),repr(tok.decode(expected,skip_special_tokens=False)))
 p=subprocess.run(['/tmp/neurx_glm47_tokenizer',model,'decode_skip',','.join(map(str,actual))],text=True,capture_output=True,check=True)
 assert p.stdout==tok.decode(expected,skip_special_tokens=True),(repr(text),repr(p.stdout),repr(tok.decode(expected,skip_special_tokens=True)))
bad=subprocess.run(['/tmp/neurx_glm47_tokenizer',model,'decode','154856'],text=True,capture_output=True);assert bad.returncode!=0 and 'unused or invalid' in bad.stderr
print(f'PASS {len(cases)} publisher-tokenizer encode/decode fixtures including Chinese, controls and long input; unused ID rejected')
