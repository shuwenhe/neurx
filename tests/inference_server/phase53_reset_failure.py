"""Test-only compiled gateway: inject failure at cancellation reset after real decode output."""
import concurrent.futures, http.client, json, os, signal, socket, subprocess, sys, time
binary, model, server_log = map(os.path.abspath, sys.argv[1:4])
expected = '/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'], text=True).strip().splitlines():
    f = [v.strip() for v in line.split(',')]
    if len(f) != 3 or not f[0].isdigit(): raise RuntimeError('unparseable GPU process: '+line)
    pid=f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv=cmd.read().split(b'\0')
    if f[1]!=expected or os.path.realpath('/proc/'+pid+'/exe')!=expected or argv!=[expected.encode(),b''] or os.stat('/proc/'+pid).st_uid!=os.getuid():
        raise RuntimeError('unverified GPU process: '+line)
    print('verified display:',line,flush=True)
free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free < 13824: raise RuntimeError('insufficient GPU free memory: '+str(free))
def gpu(): return subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free,memory.total','--format=csv,noheader'],text=True).strip()
print('GPU before:',gpu(),flush=True)
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
fault=sys.argv[4] if len(sys.argv)>4 else 'reset'
if fault not in ('reset','release'): raise ValueError('fault must be reset or release')
env=dict(os.environ, NEURX_API_KEY='phase53-local-key')
env.pop('NEURX_TEST_CANCEL_RESET_FAILURE',None); env.pop('NEURX_TEST_CANCEL_RELEASE_FAILURE',None)
env['NEURX_TEST_CANCEL_RESET_FAILURE' if fault=='reset' else 'NEURX_TEST_CANCEL_RELEASE_FAILURE']='1'
print('injected fault:',fault,flush=True)
def post(path, rid='', stream=False, max_tokens=1, prompt='Reply with the word hello.'):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
    body=json.dumps({'messages':[{'role':'user','content':prompt}],'max_tokens':max_tokens,'temperature':0,'stream':stream})
    c.request('POST',path,body=body,headers={'Authorization':'Bearer phase53-local-key','Content-Type':'application/json','X-Neurx-Request-Id':rid})
    return c,c.getresponse()
def cancel(rid):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
    c.request('POST','/v1/requests/'+rid+'/cancel',headers={'Authorization':'Bearer phase53-local-key','Content-Length':'0'})
    r=c.getresponse(); result=r.status,r.read().decode(); c.close(); return result
with open(server_log,'x') as log:
    proc=subprocess.Popen([binary,'--model',model,'--port',str(port)],env=env,stdout=log,stderr=log)
    print('server pid:',proc.pid,flush=True)
    try:
        for _ in range(100):
            if proc.poll() is not None: raise RuntimeError('server exited')
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2): break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('server did not listen')
        c,r=post('/v1/chat/completions','warm'); body=r.read().decode(); c.close()
        print('warm:',r.status,body,flush=True); assert r.status==200 and json.loads(body)['choices'][0]['message']['content']=='hello'
        c,r=post('/v1/chat/completions','failure-a',True,32,'Count from 1 to 100, separated by commas.')
        assert r.status==200
        seen=''
        while True:
            line=r.readline().decode()
            if not line: raise AssertionError('stream ended before token')
            seen+=line
            if line.startswith('data: {'):
                obj=json.loads(line[6:]); delta=obj.get('choices',[{}])[0].get('delta',{})
                if delta.get('content'): break
        print('first token:',seen,flush=True)
        def queued_request():
            qc,qr=post('/v1/chat/completions','queued-during-failure')
            result=qr.status,qr.read().decode(); qc.close(); return result
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            queued=pool.submit(queued_request)
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                with open(server_log) as f: log_text=f.read()
                if 'request_id=queued-during-failure owner=default state=QUEUED' in log_text: break
                time.sleep(.02)
            else: raise TimeoutError('queued request not observed')
            accepted=cancel('failure-a'); print('cancel accepted:',accepted,flush=True); assert accepted[0]==202
            rest=r.read().decode(); c.close(); print('stream remainder:',rest,flush=True)
            assert 'cancellation_cleanup_failed' in rest and 'request_cancelled' not in rest
            queued_result=queued.result(timeout=180); print('queued after failure:',queued_result,flush=True)
            assert queued_result[0]==503 and json.loads(queued_result[1])['error']['code']=='session_quarantined'
        c,r=post('/v1/chat/completions','after-quarantine'); body=r.read().decode(); c.close()
        print('after quarantine:',r.status,body,flush=True)
        assert r.status==503 and json.loads(body)['error']['code']=='session_quarantined'
        with open(server_log) as f: text=f.read()
        assert 'state=QUARANTINED' in text and 'request_id=failure-a owner=default state=FAILED' in text
        assert 'request_id=failure-a owner=default state=CANCELLED' not in text
        if fault=='release':
            assert 'event=RELEASE_ERROR' in text and 'resource invariant violation request_id=failure-a outstanding=1' in text
        assert 'request_id=after-quarantine owner=default session=shared-model-session' not in text
        assert 'request_id=queued-during-failure owner=default session=shared-model-session' not in text
        print('PASS: test-only injected '+fault+' failure blocked subsequent execution',flush=True)
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=20)
        print('server exit:',proc.returncode,'GPU after:',gpu(),flush=True)
