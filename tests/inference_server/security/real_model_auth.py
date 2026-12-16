import concurrent.futures, http.client, json, os, secrets, subprocess, time
from openai import OpenAI
key_a, key_b = secrets.token_hex(32), secrets.token_hex(32)
env = dict(os.environ, NEURX_API_KEYS=json.dumps({'alice':key_a,'bob':key_b}))
env.pop('NEURX_API_KEY',None)
port = 19113
log_path = os.environ['NEURX_TEST_SERVER_LOG']
log = open(log_path,'w')
p = subprocess.Popen([os.environ['NEURX_SERVER_BINARY'],'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--port',str(port)],env=env,stdout=log,stderr=log)
def req(method,path,key=None,data=None,extra=None,timeout=300):
    h = dict(extra or {})
    if key: h['Authorization'] = 'Bearer '+key
    if data is not None: h['Content-Type']='application/json'; data=json.dumps(data)
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout); c.request(method,path,body=data,headers=h)
    r=c.getresponse(); out=(r.status,r.read().decode()); c.close(); return out
try:
    for _ in range(100):
        try: req('GET','/v1/models',key_a); break
        except OSError: time.sleep(.1)
    for key,expected in [(None,401),('wrong',401),(key_a,200),(key_b,200)]:
        status,_=req('GET','/v1/models',key); assert status==expected,(status,expected)
    print('PASS missing/invalid/valid keys',flush=True)
    rid='security-'+secrets.token_hex(8)
    body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Say hello in one sentence.'}],'max_tokens':32}
    with concurrent.futures.ThreadPoolExecutor() as pool:
        f=pool.submit(req,'POST','/v1/chat/completions',key_a,body,{'X-NeurX-Request-Id':rid})
        for _ in range(200):
            _,metrics=req('GET','/metrics',key_a)
            if 'neurx_active_requests 1' in metrics: break
            time.sleep(.05)
        else: raise RuntimeError('request never active')
        path='/v1/requests/'+rid+'/cancel'
        status,_=req('POST',path,None); assert status==401,status
        status,other=req('POST',path,key_b); assert status==404,status
        status,missing=req('POST','/v1/requests/does-not-exist/cancel',key_b); assert (status,missing)==(404,other)
        status,_=req('POST',path,key_a); assert status==202,status
        status,_=req('POST',path,key_a); assert status in (202,404),status
        response=f.result(); assert response[0]==409,response
        print('PASS owner isolation, cancel and terminal response',flush=True)
    client=OpenAI(api_key=key_a,base_url='http://127.0.0.1:%d/v1'%port,timeout=300,max_retries=0)
    result=client.chat.completions.create(**body); assert result.choices
    print('PASS OpenAI SDK HTTP',flush=True)
    chunks=list(client.chat.completions.create(**body,stream=True)); assert chunks and any(x.choices for x in chunks)
    print('PASS OpenAI SDK SSE',flush=True)
    status,_=req('GET','/v1/models',key_b); assert status==200
    print('PASS post-cancel recovery',flush=True)
finally:
    p.terminate()
    try: p.wait(timeout=180)
    except subprocess.TimeoutExpired: p.kill(); p.wait()
    log.close()
    print('server_exit',p.returncode,flush=True)
