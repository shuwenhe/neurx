"""Single real-model baseline probe. Refuses to start if a GPU compute process exists."""
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import time

binary, model, logpath = map(os.path.abspath, sys.argv[1:4])
compute = subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader'], text=True).strip()
for line in compute.splitlines():
    fields = [field.strip() for field in line.split(',')]
    if len(fields) != 3 or not fields[0].isdigit(): raise RuntimeError('unparseable GPU process: ' + line)
    pid = fields[0]
    expected = '/usr/libexec/gnome-remote-desktop-daemon'
    exe = os.path.realpath('/proc/' + pid + '/exe')
    with open('/proc/' + pid + '/cmdline', 'rb') as f: argv = f.read().split(b'\0')
    if fields[1] != expected or exe != expected or argv != [expected.encode(), b''] or os.stat('/proc/' + pid).st_uid != os.getuid():
        raise RuntimeError('BLOCKED: unverified GPU compute process: ' + line)
    print('Verified display process:', line, 'uid', os.stat('/proc/' + pid).st_uid, flush=True)
free = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], text=True).strip())
# The gateway passes a 12 GiB session budget and 512 MiB CUDA headroom.
# Reserve an additional 1 GiB for runtime and temporary allocations.
if free < 12 * 1024 + 512 + 1024: raise RuntimeError('BLOCKED: insufficient GPU free memory: %d MiB' % free)
print('GPU before:', subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.used,memory.free,memory.total', '--format=csv,noheader'], text=True).strip(), flush=True)
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
env = dict(os.environ, NEURX_API_KEY='phase5-local-test-key')
with open(logpath, 'x') as log:
    proc = subprocess.Popen([binary, '--model', model, '--port', str(port)], env=env, stdout=log, stderr=log)
    try:
        for _ in range(100):
            if proc.poll() is not None: raise RuntimeError('server exited before listening')
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.2): pass
                break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('server did not listen')
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=180)
        body = json.dumps({'messages': [{'role':'user','content':'Reply with the word hello.'}], 'max_tokens':1, 'temperature':0})
        start = time.monotonic()
        conn.request('POST', '/v1/chat/completions', body=body, headers={'Authorization':'Bearer phase5-local-test-key', 'Content-Type':'application/json', 'X-Neurx-Request-Id':'phase52-baseline'})
        response = conn.getresponse(); data = response.read().decode(); conn.close()
        print('HTTP', response.status, 'seconds', round(time.monotonic()-start, 3), 'body', data[:2000], flush=True)
        payload = json.loads(data)
        if response.status != 200 or payload.get('model') != 'Qwen3.6-35B-A3B' or not payload['choices'][0]['message']['content']: sys.exit(1)
    finally:
        proc.send_signal(signal.SIGTERM)
        try: proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait(timeout=20)
        print('server exit:', proc.returncode, flush=True)
        print('GPU after:', subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.used,memory.total', '--format=csv,noheader'], text=True).strip(), flush=True)
