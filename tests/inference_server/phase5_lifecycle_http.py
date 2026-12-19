"""Exercise production HTTP/auth/registry/scheduler without loading a model."""
import concurrent.futures
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

binary = os.path.abspath(sys.argv[1])
with socket.socket() as probe:
    probe.bind(('127.0.0.1', 0))
    port = probe.getsockname()[1]
env = dict(os.environ, NEURX_API_KEYS=json.dumps({'tenant-a': 'key-a', 'tenant-b': 'key-b'}))
with tempfile.TemporaryFile(mode='w+') as log:
    process = subprocess.Popen([binary, '--model', '/nonexistent', '--port', str(port)],
                               env=env, stdout=subprocess.DEVNULL, stderr=log)
    def request(tenant, rid):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('POST', '/v1/chat/completions', body='{}', headers={
            'Authorization': 'Bearer key-' + tenant, 'Content-Type': 'application/json',
            'X-Neurx-Request-Id': rid})
        response = conn.getresponse()
        result = response.status, response.read()
        conn.close()
        return result
    try:
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.1): pass
                break
            except OSError: time.sleep(.05)
        else: raise AssertionError('server did not start')
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(request, 'a', 'A-001'), pool.submit(request, 'b', 'B-001')]
            assert [f.result()[0] for f in futures] == [400, 400]
    finally:
        process.terminate()
        process.wait(timeout=10)
    assert process.returncode == 0, process.returncode
    log.seek(0)
    lines = log.read().splitlines()
    for owner, rid in [('tenant-a', 'A-001'), ('tenant-b', 'B-001')]:
        states = [line.split(' state=')[1] for line in lines
                  if 'lifecycle ' in line and 'request_id=' + rid + ' ' in line
                  and 'owner=' + owner + ' ' in line]
        assert states == ['CREATED', 'AUTHENTICATED', 'QUEUED', 'RUNNING', 'FAILED'], states
    print('PASS: production HTTP authentication, scheduler and lifecycle failure paths')
