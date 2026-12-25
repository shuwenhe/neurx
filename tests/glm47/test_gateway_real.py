#!/usr/bin/env python3
"""Real native CPU gateway acceptance against a recorded standalone token."""
import concurrent.futures, http.client, json, os, subprocess, sys, time
from pathlib import Path
binary, model, output = sys.argv[1:]
port = 19348
headers = {'Authorization':'Bearer p053-local-test', 'Content-Type':'application/json'}
request = {'model':'glm47','messages':[{'role':'user','content':'请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。'}], 'temperature':0, 'max_tokens':1}
log = open(output + '.server.log', 'w')
p = subprocess.Popen([binary,'--model',model,'--served-model-name','glm47','--port',str(port)], env=dict(os.environ,NEURX_API_KEY='p053-local-test'), stdout=log, stderr=log)
def post(path, data, rid=None):
    h = dict(headers)
    if rid: h['X-NeurX-Request-Id'] = rid
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=400)
    start=time.monotonic(); c.request('POST',path,json.dumps(data,ensure_ascii=False).encode(),h)
    r=c.getresponse(); body=r.read(); elapsed=time.monotonic()-start; c.close()
    return r.status,body,elapsed
try:
    for _ in range(200):
        try:
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=2); c.request('GET','/v1/models',headers=headers); r=c.getresponse();r.read();c.close();break
        except OSError: time.sleep(.05)
    else: raise RuntimeError('gateway failed to start')
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        first=executor.submit(post,'/v1/chat/completions',request,'p053-running')
        time.sleep(2)
        queued=executor.submit(post,'/v1/chat/completions',request,'p053-queued')
        time.sleep(1)
        status, body, _=post('/v1/requests/p053-queued/cancel',{})
        assert status==202,(status,body)
        cancelled=queued.result(); assert cancelled[0]==409,cancelled
        status,body,nonstream=first.result(); assert status==200,(status,body)
    response=json.loads(body)
    assert response['choices'][0]['message']['content']=='这是一个',response
    assert response['choices'][0]['finish_reason']=='length',response
    assert response['usage']['prompt_tokens']==21 and response['usage']['completion_tokens']==1,response
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=400)
    start=time.monotonic(); c.request('POST','/v1/chat/completions',json.dumps(dict(request,stream=True),ensure_ascii=False).encode(),headers)
    r=c.getresponse(); assert r.status==200,r.status
    chunks=[]; first_text=None
    while True:
        line=r.readline()
        if not line: break
        if not line.startswith(b'data: '): continue
        value=line[6:].strip()
        if value==b'[DONE]': break
        item=json.loads(value); chunks.append(item)
        text=item['choices'][0]['delta'].get('content','')
        if text and first_text is None: first_text=time.monotonic()-start
    stream_total=time.monotonic()-start;c.close()
    text=''.join(x['choices'][0]['delta'].get('content','') for x in chunks)
    assert text==response['choices'][0]['message']['content'],(text,response)
    assert chunks[-1]['choices'][0]['finish_reason']=='length',chunks[-1]
    status_text=Path('/proc/%d/status'%p.pid).read_text()
    hwm=next(line for line in status_text.splitlines() if line.startswith('VmHWM:'))
    result={'nonstream':response,'nonstream_elapsed_s':nonstream,'stream_content':text,'stream_ttft_s':first_text,'stream_elapsed_s':stream_total,'queued_cancel_http':cancelled[0],'peak_rss':hwm}
    Path(output).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('PASS real nonstream and SSE match standalone first token; queued cancellation; '+json.dumps(result,ensure_ascii=False))
finally:
    p.terminate()
    try: p.wait(timeout=30)
    except subprocess.TimeoutExpired: p.kill(); p.wait()
    log.close()
