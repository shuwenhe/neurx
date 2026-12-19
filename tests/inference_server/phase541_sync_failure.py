"""Test-only production gateway: non-streaming cleanup failure returns 500."""
import concurrent.futures, http.client, json, os, signal, socket, subprocess, sys, time
binary,model,server_log=map(os.path.abspath,sys.argv[1:4])
expected='/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'],text=True).strip().splitlines():
    f=[v.strip() for v in line.split(',')]
    if len(f)!=3 or not f[0].isdigit(): raise RuntimeError('unparseable GPU process '+line)
    pid=f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv=cmd.read().split(b'\0')
    if f[1]!=expected or os.path.realpath('/proc/'+pid+'/exe')!=expected or argv!=[expected.encode(),b''] or os.stat('/proc/'+pid).st_uid!=os.getuid(): raise RuntimeError('unverified GPU process '+line)
    print('verified display:',line,flush=True)
free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free<13824: raise RuntimeError('insufficient GPU memory '+str(free))
def gpu(): return subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free,memory.total','--format=csv,noheader'],text=True).strip()
print('GPU before:',gpu(),flush=True)
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
env=dict(os.environ,NEURX_API_KEY='phase53-local-key',NEURX_TEST_CANCEL_SYNC_FAILURE='1')
env.pop('NEURX_TEST_CANCEL_RELEASE_FAILURE',None)
def request(rid,prompt,max_tokens):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
    body=json.dumps({'messages':[{'role':'user','content':prompt}],'temperature':0,'max_tokens':max_tokens})
    c.request('POST','/v1/chat/completions',body,{'Authorization':'Bearer phase53-local-key','Content-Type':'application/json','X-Neurx-Request-Id':rid})
    r=c.getresponse(); result=r.status,r.read().decode(); c.close(); return result
def cancel(rid):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=20); c.request('POST','/v1/requests/'+rid+'/cancel',headers={'Authorization':'Bearer phase53-local-key','Content-Length':'0'})
    r=c.getresponse(); result=r.status,r.read().decode(); c.close(); return result
def wait(fragment):
    end=time.monotonic()+180
    while time.monotonic()<end:
        with open(server_log) as f: text=f.read()
        if fragment in text: return
        if proc.poll() is not None: raise RuntimeError('server exited')
        time.sleep(.03)
    raise TimeoutError(fragment)
with open(server_log,'x') as log:
    proc=subprocess.Popen([binary,'--model',model,'--port',str(port)],env=env,stdout=log,stderr=log)
    print('server pid:',proc.pid,flush=True)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2): break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('server did not listen')
        warm=request('warm','Reply with the word hello.',1); print('warm:',warm,flush=True)
        assert warm[0]==200 and json.loads(warm[1])['choices'][0]['message']['content']=='hello'
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(request,'nonstream-a','Count from 1 to 100, separated by commas.',32)
            wait('request=2 first_token_ready_ms=')
            b=pool.submit(request,'nonstream-b','Reply with the word hello.',1)
            wait('request_id=nonstream-b owner=default state=QUEUED')
            reply=cancel('nonstream-a'); print('cancel:',reply,flush=True); assert reply[0]==202
            result=a.result(timeout=180); print('A:',result,flush=True)
            assert result[0]==500 and json.loads(result[1])['error']['code']=='cancellation_cleanup_failed'
            result=b.result(timeout=180); print('B:',result,flush=True)
            assert result[0]==503 and json.loads(result[1])['error']['code']=='session_quarantined'
        with open(server_log) as f: text=f.read()
        assert 'cudaDeviceSynchronize failed code=999' in text
        assert 'request_id=nonstream-a owner=default state=FAILED' in text
        assert 'request_id=nonstream-a owner=default state=CANCELLED' not in text
        assert 'request_id=nonstream-b owner=default session=shared-model-session' not in text
        print('PASS: synchronization failure returns 500 and quarantines',flush=True)
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=20)
        print('server exit:',proc.returncode,'GPU after:',gpu(),flush=True)
