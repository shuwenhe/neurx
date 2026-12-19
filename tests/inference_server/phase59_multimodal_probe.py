"""One Qwen3.6 image request through an isolated production gateway."""
import base64, http.client, json, os, signal, socket, subprocess, sys, time
binary,model,image,server_log=map(os.path.abspath,sys.argv[1:5])
expected='/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'],text=True).strip().splitlines():
    f=[x.strip() for x in line.split(',')]
    if len(f)!=3 or not f[0].isdigit(): raise RuntimeError('unparseable GPU process '+line)
    pid=f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv=cmd.read().split(b'\0')
    if f[1]!=expected or os.path.realpath('/proc/'+pid+'/exe')!=expected or argv!=[expected.encode(),b''] or os.stat('/proc/'+pid).st_uid!=os.getuid(): raise RuntimeError('unverified GPU process '+line)
    print('verified display',line,flush=True)
def gpu(): return subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free,memory.total','--format=csv,noheader'],text=True).strip()
free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free<13824: raise RuntimeError('insufficient GPU free memory: '+str(free))
print('GPU before:',gpu(),flush=True)
with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
with open(image,'rb') as f: uri='data:image/jpeg;base64,'+base64.b64encode(f.read()).decode()
env=dict(os.environ,NEURX_API_KEY='phase59-local-key')
with open(server_log,'x') as log:
    proc=subprocess.Popen([binary,'--model',model,'--port',str(port)],env=env,stdout=log,stderr=log)
    try:
        for _ in range(200):
            if proc.poll() is not None: raise RuntimeError('server exited before listening')
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2): break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('server did not listen')
        body=json.dumps({'messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':uri}},{'type':'text','text':'Describe the image briefly.'}]}],'max_tokens':1,'temperature':0})
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=600)
        conn.request('POST','/v1/chat/completions',body,{'Authorization':'Bearer phase59-local-key','Content-Type':'application/json','X-Neurx-Request-Id':'phase59-image'})
        response=conn.getresponse(); data=response.read().decode(); conn.close(); print('HTTP',response.status,data,flush=True)
        payload=json.loads(data)
        if response.status!=200 or not payload['choices'][0]['message']['content']: raise RuntimeError('image inference failed')
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=20)
        print('server exit:',proc.returncode,'GPU after:',gpu(),flush=True)
