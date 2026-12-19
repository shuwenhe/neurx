"""Serialized production gateway baseline and cancellation probe; run only on an idle GPU."""
import concurrent.futures, http.client, json, os, signal, socket, struct, subprocess, sys, time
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
        normal('tcp-warmup')
        def raw(rid):
            payload=json.dumps({'messages':[{'role':'user','content':'Reply with the word hello.'}],'max_tokens':16,'temperature':0}).encode()
            c=socket.create_connection(('127.0.0.1',port),timeout=10)
            head=('POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer phase5-local-test-key\r\nContent-Type: application/json\r\nX-Neurx-Request-Id: '+rid+'\r\nContent-Length: '+str(len(payload))+'\r\nConnection: close\r\n\r\n').encode()
            c.sendall(head+payload); return c
        active=raw('tcp-rst-active')
        wait_log('request_id=tcp-rst-active owner=default session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=ACQUIRED')
        queued=raw('tcp-rst-queued')
        wait_log('request_id=tcp-rst-queued owner=default state=QUEUED')
        queued.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0)); queued.close()
        active.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0)); active.close()
        wait_log('request_id=tcp-rst-active owner=default state=CANCELLED')
        wait_log('request_id=tcp-rst-queued owner=default state=CANCELLED')
        wait_log('request_id=tcp-rst-active owner=default session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=RELEASED')
        normal('tcp-after-rst')
        half=raw('tcp-half-close'); half.shutdown(socket.SHUT_WR); half.settimeout(180)
        data=b''
        while True:
            part=half.recv(65536)
            if not part: break
            data+=part
        half.close(); print('half-close response:',data.decode()[:1000],flush=True)
        assert b'HTTP/1.1 200' in data
        wait_log('request_id=tcp-half-close owner=default state=COMPLETED')
        print('PASS: scoped production TCP RST and half-close probe',flush=True)
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=20)
        print('server exit:',proc.returncode,'GPU after:',gpu(),flush=True)
