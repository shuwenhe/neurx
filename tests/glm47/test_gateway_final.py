#!/usr/bin/env python3
"""Smoke-test the final isolated gateway with a real greedy checkpoint token."""
import http.client,json,os,subprocess,sys,time
from pathlib import Path
binary,model,out=sys.argv[1:];port=19350
h={'Authorization':'Bearer p053-local-test','Content-Type':'application/json'}
req={'model':'glm47','messages':[{'role':'user','content':'请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。'}],'temperature':0,'max_tokens':1}
log=open(out+'.server.log','w');p=subprocess.Popen([binary,'--model',model,'--served-model-name','glm47','--port',str(port)],env=dict(os.environ,NEURX_API_KEY='p053-local-test'),stdout=log,stderr=log)
try:
 for _ in range(200):
  try:
   c=http.client.HTTPConnection('127.0.0.1',port,timeout=2);c.request('GET','/v1/models',headers=h);r=c.getresponse();r.read();c.close();break
  except OSError:time.sleep(.05)
 else:raise RuntimeError('gateway failed to start')
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=400); start=time.monotonic();c.request('POST','/v1/chat/completions',json.dumps(req,ensure_ascii=False).encode(),h);r=c.getresponse();body=r.read();elapsed=time.monotonic()-start;c.close();assert r.status==200,(r.status,body)
 result=json.loads(body);assert result['choices'][0]['message']['content']=='这是一个' and result['choices'][0]['finish_reason']=='length',result
 assert result['usage']['prompt_tokens']==21 and result['usage']['completion_tokens']==1,result
 Path(out).write_text(json.dumps({'response':result,'elapsed_s':elapsed},ensure_ascii=False,indent=2)+'\n')
 print('PASS final CPU gateway real greedy token matches standalone; elapsed_s=%.3f'%elapsed)
finally:
 p.terminate()
 try:p.wait(timeout=30)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 log.close()
