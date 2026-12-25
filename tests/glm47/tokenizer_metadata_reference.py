"""Compare checkpoint tokenizer metadata with publisher tokenizer data, no model execution."""
import json,struct,sys
model,reference=sys.argv[1:];pub=json.load(open(reference));wanted={}
with open(model,'rb') as f:
 def read(n):
  b=f.read(n)
  if len(b)!=n:raise EOFError()
  return b
 def u32():return struct.unpack('<I',read(4))[0]
 def u64():return struct.unpack('<Q',read(8))[0]
 def string():return read(u64()).decode('utf8')
 def val(t):
  formats={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
  if t in formats:return struct.unpack('<'+formats[t],read(struct.calcsize(formats[t])))[0]
  if t==8:return string()
  if t==9:
   st=u32();n=u64();return [val(st) for _ in range(n)]
  raise ValueError(t)
 assert read(4)==b'GGUF' and u32()==3
 _=u64();count=u64()
 for _ in range(count):
  key=string();t=u32();v=val(t)
  if key.startswith('tokenizer.ggml.'):wanted[key]=v
vocab=wanted['tokenizer.ggml.tokens'];types=wanted['tokenizer.ggml.token_type'];merges=wanted['tokenizer.ggml.merges'];model=pub['model'];assert model['type']=='BPE' and model['ignore_merges'] is True
assert len(vocab)==len(types)==154880 and len(merges)==len(model['merges'])==321649
assert all(vocab[i]==token and types[i]==1 for token,i in model['vocab'].items())
for added in pub['added_tokens']:
 i=added['id'];assert vocab[i]==added['content'];expected_type=3 if added['special'] or i in (154838,154839,154840,154852,154853,154854,154855) else 4;assert types[i]==expected_type
expected=[' '.join(m) if isinstance(m,list) else m for m in model['merges']];assert merges==expected
assert all(types[i]==5 for i in range(154856,154880))
print('PASS all 154820 publisher vocabulary IDs, 36 added-token strings and 321649 ordered merges match GGUF (7 non-special publisher tokens labeled control); 24 unused rows')
