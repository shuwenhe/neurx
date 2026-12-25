import os,pathlib,struct,subprocess,sys,tempfile
model=pathlib.Path(sys.argv[1]); size=model.stat().st_size
with model.open('rb') as f:head=bytearray(f.read(10*1024*1024))
name=b'output.weight';pattern=struct.pack('<Q',len(name))+name+struct.pack('<I',2);idx=head.find(pattern);assert idx>=0 and head.find(pattern,idx+1)<0
# Change the second dimension from 154880 to 154879 while preserving a valid quantized row width.
offset=idx+len(pattern)+8;assert struct.unpack_from('<Q',head,offset)[0]==154880;struct.pack_into('<Q',head,offset,154879)
with tempfile.NamedTemporaryFile(dir='/tmp') as f:
 f.write(head);f.flush();os.ftruncate(f.fileno(),size)
 p=subprocess.run(['/tmp/neurx_glm47_model_test',f.name],text=True,capture_output=True,timeout=30)
 assert p.returncode!=0 and 'invalid tensor output.weight' in p.stderr,(p.returncode,p.stdout,p.stderr)
 print('PASS wrong output shape rejected by native model loader:',p.stderr.strip())
# Unknown rotary scaling is not supported by the execution backend.
with model.open('rb') as f:scaled=bytearray(f.read(10*1024*1024))
old=b'tokenizer.ggml.eom_token_id';new=b'deepseek2.rope.scaling.type';assert len(old)==len(new) and scaled.count(old)==1
where=scaled.find(old);scaled[where:where+len(old)]=new
with tempfile.NamedTemporaryFile(dir='/tmp') as f:
 f.write(scaled);f.flush();os.ftruncate(f.fileno(),size)
 p=subprocess.run(['/tmp/neurx_glm47_model_test',f.name],text=True,capture_output=True,timeout=30)
 assert p.returncode!=0 and 'unsupported rotary scaling' in p.stderr,(p.returncode,p.stdout,p.stderr)
 print('PASS unsupported rotary scaling rejected by native model loader')
