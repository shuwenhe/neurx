"""Verify failed model initialization retains useful diagnostics and stays unavailable."""
import http.client, json, os, socket, subprocess, sys, tempfile, time
binary=os.path.abspath(sys.argv[1])
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
with tempfile.TemporaryFile(mode='w+') as log:
    proc=subprocess.Popen([binary,'--model','/nonexistent-neurx-phase53-model','--port',str(port)],env=dict(os.environ,NEURX_API_KEY='test-key'),stdout=log,stderr=log)
    try:
        for _ in range(200):
            if proc.poll() is not None: raise AssertionError('server exited')
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.1): break
            except OSError: time.sleep(.05)
        else: raise AssertionError('server did not listen')
        for rid in ('first','second'):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
            body=json.dumps({'messages':[{'role':'user','content':'hello'}], 'max_tokens':1})
            c.request('POST','/v1/chat/completions',body,{'Authorization':'Bearer test-key','Content-Type':'application/json','X-Neurx-Request-Id':rid})
            r=c.getresponse(); value=json.loads(r.read()); c.close()
            assert r.status==503 and value['error']['code']=='model_not_ready',value
            assert value['error']['message'].startswith('model not ready: '),value
    finally:
        proc.terminate(); proc.wait(timeout=30)
    assert proc.returncode==0
    log.seek(0); data=log.read()
    assert 'model_initialization_failed=' in data and 'state=FAILED' in data
print('PASS: failed model initialization retains diagnostics and remains unavailable')
