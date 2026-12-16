import http.client, os, secrets, subprocess, sys, time
binary = os.environ['NEURX_SERVER_BINARY']
key = secrets.token_hex(32)
env = dict(os.environ, NEURX_API_KEY=key)
p = subprocess.Popen([binary, '--model', '/app/shuwen/model/Qwen3.6-35B-A3B', '--port', '19112'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def get(headers):
    c = http.client.HTTPConnection('127.0.0.1', 19112, timeout=3)
    c.request('GET', '/v1/models', headers=headers)
    r = c.getresponse(); r.read(); c.close(); return r.status
try:
    for _ in range(100):
        try: status = get({}); break
        except OSError: time.sleep(.1)
    print('missing key:', status, '(expected 401)')
    assert status == 401
    assert get({'Authorization':'Bearer wrong'}) == 401
    assert get({'Authorization':'Bearer '+key}) == 200
    print('PASS')
finally:
    p.terminate(); p.wait(timeout=10)
