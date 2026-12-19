"""Exercise a test-only cancellation cleanup barrier through the real gateway."""
import concurrent.futures, http.client, json, os, signal, socket, subprocess, sys, tempfile, time
binary, model, logpath, mode = sys.argv[1:]
binary, model, logpath = map(os.path.abspath, (binary, model, logpath))
assert mode in ('success', 'failure')
with socket.socket() as s:
    s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
def request(path, body=None, rid=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=180)
    h = {'Authorization':'Bearer phase542-key', 'Content-Type':'application/json'}
    if rid: h['X-Neurx-Request-Id'] = rid
    c.request('POST', path, body, h)
    r = c.getresponse(); result = (r.status, r.read().decode()); c.close(); return result
def infer(rid):
    return request('/v1/chat/completions', json.dumps({'messages':[{'role':'user','content':'Count from 1 to 100.'}],'temperature':0,'max_tokens':(32 if rid == 'phase542-a' else 1)}), rid)
def wait(fragment, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with open(logpath) as f: text = f.read()
        if fragment in text: return text
        if proc.poll() is not None: raise RuntimeError('server exited before '+fragment)
        time.sleep(.02)
    raise TimeoutError(fragment)
with tempfile.TemporaryDirectory(prefix='neurx542-') as tmp:
    fifo = os.path.join(tmp, 'release'); os.mkfifo(fifo)
    # O_RDWR prevents FIFO open from blocking and lets cleanup proceed on failure.
    release = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    env = dict(os.environ, NEURX_API_KEY='phase542-key', NEURX_TEST_CLEANUP_BARRIER=fifo)
    for key in ('NEURX_TEST_CANCEL_SYNC_FAILURE','NEURX_TEST_CANCEL_RESET_FAILURE','NEURX_TEST_CANCEL_RELEASE_FAILURE'): env.pop(key, None)
    if mode == 'failure': env['NEURX_TEST_CANCEL_SYNC_FAILURE'] = '1'
    with open(logpath, 'x') as log:
        proc = subprocess.Popen([binary,'--model',model,'--port',str(port)], env=env, stdout=log, stderr=log)
        print('pid', proc.pid, flush=True)
        try:
            for _ in range(200):
                try:
                    with socket.create_connection(('127.0.0.1',port), timeout=.2): break
                except OSError: time.sleep(.1)
            else: raise RuntimeError('server did not listen')
            warm = request('/v1/chat/completions',json.dumps({'messages':[{'role':'user','content':'Reply with the word hello.'}],'temperature':0,'max_tokens':1}),'warm')
            assert warm[0] == 200, warm
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                a = pool.submit(infer,'phase542-a')
                wait('request=2 first_token_ready_ms=')
                queued = [pool.submit(infer,'phase542-'+x) for x in ('b','c','d')]
                for x in ('b','c','d'): wait('request_id=phase542-'+x+' owner=default state=QUEUED')
                assert request('/v1/requests/phase542-a/cancel', '')[0] == 202
                wait('test_cleanup_barrier_entered', 40)
                proc.send_signal(signal.SIGTERM)
                wait('shutdown_scheduler_stopped', 10)
                text = open(logpath).read()
                assert proc.poll() is None
                assert 'request_id=phase542-a owner=default session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=RELEASED' not in text
                for q in queued:
                    result=q.result(timeout=10); print('queued',result,flush=True); assert result[0] == 503, result
                try:
                    infer('phase542-after-shutdown')
                    raise AssertionError('listener accepted after shutdown')
                except (ConnectionRefusedError, ConnectionResetError, http.client.RemoteDisconnected): pass
                proc.send_signal(signal.SIGTERM)
                os.write(release,b'x')
                result=a.result(timeout=180); print('A',result,flush=True)
                assert result[0] == (500 if mode == 'failure' else 409), result
            proc.wait(timeout=30); assert proc.returncode == 0, proc.returncode
            text = open(logpath).read()
            assert text.count('request_id=phase542-a owner=default state='+('FAILED' if mode=='failure' else 'CANCELLED')) == 1
            assert text.count('request_id=phase542-a owner=default session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=RELEASED') == 1
            for x in ('b','c','d'): assert 'request_id=phase542-'+x+' owner=default session=shared-model-session' not in text
            if mode == 'failure':
                assert 'state=QUARANTINED' in text
                assert 'quarantined_model_retained_for_process_teardown' in text
                assert 'test_model_destructor_entered' not in text
            else:
                assert 'quarantined_model_retained_for_process_teardown' not in text
                assert 'test_model_destructor_entered' in text
            print('PASS',mode,flush=True)
        finally:
            try: os.write(release,b'x')
            except OSError: pass
            os.close(release)
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                try: proc.wait(timeout=30)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=20)
            print('exit',proc.returncode,flush=True)
