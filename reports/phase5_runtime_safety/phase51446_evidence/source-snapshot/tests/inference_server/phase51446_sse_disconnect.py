"""Guarded real-model SSE disconnect and same-process recovery probe.

Usage: python3 phase51446_sse_disconnect.py GATEWAY MODEL SERVER_LOG
The client uses an abortive close after the first content delta; no cancellation
endpoint is called. This observes one decode disconnect, not all race phases.
"""

import http.client
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import time


binary, model, server_log = map(os.path.abspath, sys.argv[1:4])

# Keep admission identical to phase53_decode_cancel.py. Do not bypass it.
expected = '/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader'], text=True).strip().splitlines():
    f = [v.strip() for v in line.split(',')]
    if len(f) != 3 or not f[0].isdigit():
        raise RuntimeError('unparseable GPU process ' + line)
    pid = f[0]
    with open('/proc/' + pid + '/cmdline', 'rb') as cmd:
        argv = cmd.read().split(b'\0')
    if f[1] != expected or os.path.realpath('/proc/' + pid + '/exe') != expected or argv != [expected.encode(), b''] or os.stat('/proc/' + pid).st_uid != os.getuid():
        raise RuntimeError('unverified GPU process ' + line)
    print('verified display:', line, flush=True)
free = int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], text=True).strip())
if free < 13824:
    raise RuntimeError('insufficient free GPU memory ' + str(free))


def gpu():
    return subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used,memory.free,memory.total', '--format=csv,noheader'], text=True).strip()


print('GPU before:', gpu(), flush=True)
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
env = dict(os.environ, NEURX_API_KEY='phase53-local-key')


def normal(request_id):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=180)
    try:
        body = json.dumps({'messages': [{'role': 'user', 'content': 'Reply with the word hello.'}],
                           'max_tokens': 1, 'temperature': 0, 'stream': False})
        conn.request('POST', '/v1/chat/completions', body=body,
                     headers={'Authorization': 'Bearer phase53-local-key',
                              'Content-Type': 'application/json',
                              'X-Neurx-Request-Id': request_id})
        response = conn.getresponse()
        data = response.read().decode()
        print(request_id, 'status:', response.status, 'body:', data, flush=True)
        return response.status, data
    finally:
        conn.close()


def disconnect_after_first_content():
    body = json.dumps({'messages': [{'role': 'user', 'content': 'Count from 1 to 100, separated by commas.'}],
                       'max_tokens': 32, 'temperature': 0, 'stream': True}).encode()
    headers = (b'POST /v1/chat/completions HTTP/1.1\r\n'
               b'Host: 127.0.0.1\r\n'
               b'Authorization: Bearer phase53-local-key\r\n'
               b'Content-Type: application/json\r\n'
               b'X-Neurx-Request-Id: phase51446-disconnect\r\n'
               b'Connection: close\r\n'
               + ('Content-Length: %d\r\n\r\n' % len(body)).encode())
    client = socket.create_connection(('127.0.0.1', port), timeout=180)
    try:
        client.settimeout(180)
        client.sendall(headers + body)
        buffer = b''
        headers_received = False
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            client.settimeout(max(0.01, deadline - time.monotonic()))
            chunk = client.recv(65536)
            if not chunk:
                raise RuntimeError('stream ended before first content delta')
            buffer += chunk
            if not headers_received:
                if b'\r\n\r\n' not in buffer:
                    continue
                head, buffer = buffer.split(b'\r\n\r\n', 1)
                print('stream response:', head.split(b'\r\n', 1)[0].decode(), flush=True)
                if not head.startswith(b'HTTP/1.1 200 '):
                    raise RuntimeError('stream response was not HTTP 200')
                headers_received = True
            while b'\n' in buffer:
                line, buffer = buffer.split(b'\n', 1)
                if not line.startswith(b'data: {'):
                    continue
                event = json.loads(line[6:])
                delta = event.get('choices', [{}])[0].get('delta', {})
                if delta.get('content'):
                    print('first content:', repr(delta['content']), flush=True)
                    # SO_LINGER(1, 0) requests an abortive close (TCP RST).
                    client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
                    return
        raise TimeoutError('first content delta')
    finally:
        client.close()
        print('stream client closed', flush=True)


def wait_for_outcome(proc, seconds=120):
    deadline = time.monotonic() + seconds
    fragments = {
        'cancelled': 'request_id=phase51446-disconnect owner=default state=CANCELLED',
        'failed': 'request_id=phase51446-disconnect owner=default state=FAILED',
        'quarantined': 'state=QUARANTINED',
    }
    while time.monotonic() < deadline:
        with open(server_log) as f:
            data = f.read()
        for outcome, fragment in fragments.items():
            if fragment in data:
                return outcome
        if proc.poll() is not None:
            return 'server_exited'
        time.sleep(.05)
    return 'timeout'


with open(server_log, 'x') as log:
    proc = subprocess.Popen([binary, '--model', model, '--port', str(port)], env=env, stdout=log, stderr=log)
    print('server pid:', proc.pid, flush=True)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError('server exited before listening')
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.2):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError('server did not listen')
        status, data = normal('phase51446-disconnect-warm')
        assert status == 200 and json.loads(data)['choices'][0]['message']['content'] == 'hello'
        disconnect_after_first_content()
        outcome = wait_for_outcome(proc)
        print('observed disconnected request outcome:', outcome, flush=True)
        try:
            status, data = normal('phase51446-disconnect-recovery')
        except Exception as error:
            print('recovery request error:', repr(error), flush=True)
            raise
        recovered = status == 200 and json.loads(data)['choices'][0]['message']['content'] == 'hello'
        with open(server_log) as f:
            final_log = f.read()
        recovered = recovered and 'request_id=phase51446-disconnect-recovery owner=default state=COMPLETED' in final_log
        if outcome != 'cancelled' or not recovered:
            raise AssertionError('disconnect cancellation or same-process recovery not observed')
        print('PASS: first SSE content, abortive disconnect, cancellation, and same-process recovery', flush=True)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=20)
        print('server exit:', proc.returncode, 'GPU after:', gpu(), flush=True)
