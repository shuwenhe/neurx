"""Serialized production gateway baseline and cancellation probe; run only on an idle GPU."""
import concurrent.futures, http.client, json, os, signal, socket, subprocess, sys, time
binary, model, server_log = map(os.path.abspath, sys.argv[1:4])
expected = '/usr/libexec/gnome-remote-desktop-daemon'
compute = subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'], text=True).strip()
for line in compute.splitlines():
    f = [v.strip() for v in line.split(',')]
    if len(f) != 3 or not f[0].isdigit(): raise RuntimeError('BLOCKED: unparseable GPU process ' + line)
    pid = f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv = cmd.read().split(b'\0')
    if f[1] != expected or os.path.realpath('/proc/'+pid+'/exe') != expected or argv != [expected.encode(),b''] or os.stat('/proc/'+pid).st_uid != os.getuid():
        raise RuntimeError('BLOCKED: unverified compute process ' + line)
    print('verified display:', line, flush=True)
free = int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free < 13824: raise RuntimeError('BLOCKED: free GPU memory %d MiB below 13824 MiB' % free)
def gpu(): return subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free,memory.total','--format=csv,noheader'],text=True).strip()
print('GPU before:', gpu(), flush=True)
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
env=dict(os.environ, NEURX_API_KEY='phase5-local-test-key')
def request(rid, max_tokens=1):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
    body=json.dumps({'messages':[{'role':'user','content':'Reply with the word hello.'}],'max_tokens':max_tokens,'temperature':0})
    conn.request('POST','/v1/chat/completions',body=body,headers={'Authorization':'Bearer phase5-local-test-key','Content-Type':'application/json','X-Neurx-Request-Id':rid})
    resp=conn.getresponse(); result=(resp.status,resp.read().decode()); conn.close(); return result
def cancel(rid):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    conn.request('POST','/v1/requests/'+rid+'/cancel',headers={'Authorization':'Bearer phase5-local-test-key','Content-Length':'0'})
    r=conn.getresponse(); result=(r.status,r.read().decode()); conn.close(); return result
def wait_log(fragment, seconds=120):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        with open(server_log) as f: data=f.read()
        if fragment in data: return
        if proc.poll() is not None: raise RuntimeError('server exited')
        time.sleep(.05)
    raise TimeoutError(fragment)
def normal(rid):
    status, body=request(rid); print(rid, status, body, flush=True)
    obj=json.loads(body); assert status==200 and obj['model']=='Qwen3.6-35B-A3B' and obj['choices'][0]['message']['content']
with open(server_log,'x') as log:
    proc=subprocess.Popen([binary,'--model',model,'--port',str(port)],env=env,stdout=log,stderr=log)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2): break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('server failed to listen')
        normal('phase52-normal-1'); normal('phase52-normal-2')
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(request,'phase52-cancel-a',32)
            wait_log('request_id=phase52-cancel-a owner=default session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=ACQUIRED')
            b=pool.submit(request,'phase52-queued-b',1)
            wait_log('request_id=phase52-queued-b owner=default state=QUEUED')
            time.sleep(2)
            result=cancel('phase52-cancel-a'); print('cancel response:',result,flush=True); assert result[0]==202
            print('A response:',a.result(timeout=180),flush=True)
            status, body=b.result(timeout=180); print('B response:',status,body,flush=True)
            obj=json.loads(body); assert status==200 and obj['choices'][0]['message']['content']
        wait_log('request_id=phase52-cancel-a owner=default state=CANCELLED')
        wait_log('request_id=phase52-cancel-a owner=default session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=RELEASED')
        normal('phase52-after-cancel')
        print('PASS: scoped real-model serial cancellation probe',flush=True)
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=20)
        print('server exit:',proc.returncode,'GPU after:',gpu(),flush=True)
