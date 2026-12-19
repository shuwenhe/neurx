"""Real production decode cancellation and same-server recovery, with GPU admission."""
import concurrent.futures, http.client, json, os, signal, socket, subprocess, sys, time
binary, model, server_log = map(os.path.abspath,sys.argv[1:4])
expected='/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'],text=True).strip().splitlines():
    f=[v.strip() for v in line.split(',')]
    if len(f)!=3 or not f[0].isdigit(): raise RuntimeError('unparseable GPU process '+line)
    pid=f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv=cmd.read().split(b'\0')
    if f[1]!=expected or os.path.realpath('/proc/'+pid+'/exe')!=expected or argv!=[expected.encode(),b''] or os.stat('/proc/'+pid).st_uid!=os.getuid(): raise RuntimeError('unverified GPU process '+line)
    print('verified display:',line,flush=True)
free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free<13824: raise RuntimeError('insufficient free GPU memory '+str(free))
def gpu(): return subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free,memory.total','--format=csv,noheader'],text=True).strip()
print('GPU before:',gpu(),flush=True)
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
env=dict(os.environ,NEURX_API_KEY='phase53-local-key')
def post(rid,prompt='Reply with the word hello.',stream=False,max_tokens=1):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=180)
    body=json.dumps({'messages':[{'role':'user','content':prompt}],'max_tokens':max_tokens,'temperature':0,'stream':stream})
    c.request('POST','/v1/chat/completions',body=body,headers={'Authorization':'Bearer phase53-local-key','Content-Type':'application/json','X-Neurx-Request-Id':rid})
    return c,c.getresponse()
def normal(rid):
    c,r=post(rid); data=r.read().decode(); c.close(); print(rid,r.status,data,flush=True)
    assert r.status==200 and json.loads(data)['choices'][0]['message']['content']=='hello'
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
        normal('decode-warm')
        c,r=post('decode-a','Count from 1 to 100, separated by commas.',True,32)
        assert r.status==200
        while True:
            line=r.readline().decode()
            if not line: raise AssertionError('stream ended before a token')
            if line.startswith('data: {'):
                obj=json.loads(line[6:]); delta=obj.get('choices',[{}])[0].get('delta',{})
                if delta.get('content'): print('first content:',delta['content'],flush=True); break
        accepted=cancel('decode-a'); print('cancel:',accepted,flush=True); assert accepted[0]==202
        rest=r.read().decode(); c.close(); print('stream remainder:',rest,flush=True)
        assert 'request_cancelled' in rest and 'cancellation_cleanup_failed' not in rest
        normal('decode-recovery')
        with open(server_log) as f: logtext=f.read()
        assert 'request_id=decode-a owner=default state=CANCELLED' in logtext
        assert 'request_id=decode-recovery owner=default state=COMPLETED' in logtext
        assert 'state=QUARANTINED' not in logtext
        print('PASS: streamed token, cancellation, and same-process recovery',flush=True)
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=20)
        print('server exit:',proc.returncode,'GPU after:',gpu(),flush=True)
