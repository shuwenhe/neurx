#!/usr/bin/env python3
import json, os, socket, subprocess, threading, time, urllib.request
binary = '/tmp/neurx-v1-acceptance-20261216/neurx_serve'
port = 18987
model = 'neurx-qwen3.6-35b-a3b'
url = f'http://127.0.0.1:{port}'
body = json.dumps({'model':model,'messages':[{'role':'user','content':'Count from one to twenty.'}],'max_tokens':20,'temperature':0}).encode()
def call():
    req=urllib.request.Request(url+'/v1/chat/completions',body,{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=300) as r: print('active_response',r.status,r.read().decode(),flush=True)
def metrics():
    with urllib.request.urlopen(url+'/metrics',timeout=5) as r:
        return dict((k,int(v)) for k,v in (line.split() for line in r.read().decode().splitlines()))
with open('reports/v1_acceptance_20261216_task2/disconnect-server.log','w') as log:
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
        s.close(); time.sleep(3)
        queued=metrics()['neurx_queued_requests']; print('queued_three_seconds_after_disconnect',queued,flush=True)
        print('FAIL queued disconnect not cancelled' if queued else 'PASS queued disconnect cancelled',flush=True)
        worker.join(timeout=300)
        if worker.is_alive(): raise RuntimeError('active request timed out')
        if queued: raise SystemExit(1)
    finally:
        p.terminate()
        try: p.wait(timeout=120)
        except subprocess.TimeoutExpired: p.kill(); p.wait()
        print('server_exit',p.returncode,flush=True)
