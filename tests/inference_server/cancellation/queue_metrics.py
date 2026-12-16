#!/usr/bin/env python3
import json, os, socket, struct, subprocess, threading, time, urllib.request
binary = os.path.realpath(os.environ.get('NEURX_SERVER_BINARY', '/tmp/neurx-v1-acceptance-20261216/neurx_serve'))
port = int(os.environ.get('NEURX_TEST_PORT', '18991'))
model = 'neurx-qwen3.6-35b-a3b'
url = f'http://127.0.0.1:{port}'
body = json.dumps({'model':model,'messages':[{'role':'user','content':'Count from one to twenty.'}],'max_tokens':1,'temperature':0}).encode()
outcomes = []
def call():
    req=urllib.request.Request(url+'/v1/chat/completions',body,{'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=300) as r:
            response = r.read().decode(); print('active_response',r.status,response,flush=True); outcomes.append((r.status,response))
    except Exception as exc:
        detail = exc.read().decode() if hasattr(exc, 'read') else ''
        print('active_error',repr(exc),detail,flush=True); outcomes.append((None,repr(exc)))
def metrics():
    with urllib.request.urlopen(url+'/metrics',timeout=5) as r:
        return dict((k,float(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
with open(os.environ.get('NEURX_TEST_SERVER_LOG', 'reports/v1_acceptance_20261216_task2_1/rst-server.txt'),'w') as log:
    p=subprocess.Popen([binary,'--model','/app/shuwen/model/Qwen3.6-35B-A3B','--served-model-name',model,'--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
    try:
        time.sleep(1)
        print('pid',p.pid,'exe',os.readlink(f'/proc/{p.pid}/exe'),flush=True)
        worker=threading.Thread(target=call); worker.start()
        deadline=time.monotonic()+15
        while metrics()['neurx_active_requests'] != 1:
            if time.monotonic()>deadline: raise RuntimeError('active request not admitted')
            time.sleep(.1)
        s=socket.create_connection(('127.0.0.1',port))
        s.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
        deadline=time.monotonic()+15
        while metrics()['neurx_queued_requests'] != 1:
            if time.monotonic()>deadline: raise RuntimeError('second request not queued')
            time.sleep(.1)
        print('queued_before_disconnect',metrics()['neurx_queued_requests'],flush=True)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0)); s.close(); time.sleep(3)
        snapshot=metrics(); print('cancel_metrics',snapshot,flush=True)
        queued=snapshot['neurx_queued_requests']; print('queued_three_seconds_after_disconnect',queued,flush=True)
        print('queued_cancel_observation', 'FAIL' if queued else 'candidate PASS',flush=True)
        worker.join(timeout=300)
        if worker.is_alive(): raise RuntimeError('active request timed out')
        assert outcomes and outcomes[0][0] == 200, 'active real-model request failed'
        assert snapshot.get('neurx_cancelled_requests_total',0) == 1, 'missing cancelled request counter'
        assert 'neurx_queue_wait_seconds_sum' in snapshot and 'neurx_queue_wait_seconds_max' in snapshot, 'missing queue wait metrics'
        if queued: raise SystemExit(1)
        print('PASS queued disconnect cancelled and active real-model request completed',flush=True)
    finally:
        p.terminate()
        try: p.wait(timeout=120)
        except subprocess.TimeoutExpired: p.kill(); p.wait()
        print('server_exit',p.returncode,flush=True)
