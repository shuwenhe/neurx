#!/usr/bin/env python3
"""Cancel an active CPU prefill and check that the model remains usable."""
import concurrent.futures,http.client,json,os,subprocess,sys,time
from pathlib import Path
binary,model,out=sys.argv[1:];port=19349
headers={'Authorization':'Bearer p053-local-test','Content-Type':'application/json'}
request={'model':'glm47','messages':[{'role':'user','content':'请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。'}],'temperature':0,'max_tokens':1}
log=open(out+'.server.log','w'); p=subprocess.Popen([binary,'--model',model,'--served-model-name','glm47','--port',str(port)],env=dict(os.environ,NEURX_API_KEY='p053-local-test'),stdout=log,stderr=log)
def post(path,data,rid=None):
 h=dict(headers)
 if rid: h['X-NeurX-Request-Id']=rid
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=400); start=time.monotonic();c.request('POST',path,json.dumps(data,ensure_ascii=False).encode(),h);r=c.getresponse();body=r.read();c.close();return r.status,body,time.monotonic()-start
try:
 for _ in range(200):
  try:
   c=http.client.HTTPConnection('127.0.0.1',port,timeout=2);c.request('GET','/v1/models',headers=headers);r=c.getresponse();r.read();c.close();break
  except OSError:time.sleep(.05)
 else:raise RuntimeError('gateway failed to start')
 oversized=dict(request,stream=True,messages=[{'role':'user','content':'test '*6000}])
 status,body,_=post('/v1/chat/completions',oversized,'p053-oversized')
 assert status==200 and b'invalid_request_error' in body and b'[DONE]' in body,(status,body[:200])
 with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
  f=pool.submit(post,'/v1/chat/completions',request,'p053-active')
  time.sleep(2)
  t=time.monotonic();status,body,_=post('/v1/requests/p053-active/cancel',{}); assert status==202,(status,body)
  cancelled=f.result();delay=time.monotonic()-t; assert cancelled[0]==409,cancelled
 concise = dict(request, messages=[{'role':'system','content':'请用中文在80字以内回答。'}, *request['messages']], max_tokens=64)
 status,body,elapsed=post('/v1/chat/completions',concise,'p053-after-cancel');assert status==200,(status,body)
 result=json.loads(body)
 expected='大语言模型是基于海量文本训练的AI，能理解和生成人类语言。其核心架构Transformer通过“自注意力机制”捕捉词语间的关联，从而精准处理上下文信息。'
 assert result['choices'][0]['message']['content']==expected,result
 assert result['choices'][0]['finish_reason']=='stop' and result['usage']['prompt_tokens']==31 and result['usage']['completion_tokens']==39,result
 data={'active_cancel_http':cancelled[0],'cancel_wait_s':delay,'post_cancel_response':result,'post_cancel_elapsed_s':elapsed}
 Path(out).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 print('PASS active cancellation and subsequent real native request: '+json.dumps(data,ensure_ascii=False))
finally:
 p.terminate()
 try:p.wait(timeout=30)
 except subprocess.TimeoutExpired:p.kill();p.wait()
 log.close()
