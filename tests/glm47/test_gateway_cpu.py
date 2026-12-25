#!/usr/bin/env python3
import http.client, json, os, subprocess, sys, time
binary, model = sys.argv[1:]
port = 19347
env = dict(os.environ, NEURX_API_KEY='p053-local-test')
p = subprocess.Popen([binary, '--model', model, '--served-model-name', 'glm47', '--port', str(port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
            conn.request('GET', '/v1/models', headers={'Authorization':'Bearer p053-local-test'})
            response = conn.getresponse(); data = json.loads(response.read()); conn.close()
            assert response.status == 200 and data['data'][0]['id'] == 'glm47'
            break
        except (OSError, ConnectionError): time.sleep(.05)
    else: raise AssertionError('gateway did not start')
    for request in [dict(model='wrong', messages=[dict(role='user',content='test')]), dict(model='glm47', messages=[], max_tokens=1), dict(model='glm47', messages=[dict(role='user',content='test')], max_tokens=0), dict(model='glm47', messages=[dict(role='user',content='test')], temperature=-1), dict(model='glm47', messages=[dict(role='user',content='test')], top_p=0), dict(model='glm47', messages=[dict(role='tool',content='test')])]:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('POST','/v1/chat/completions', json.dumps(request), {'Authorization':'Bearer p053-local-test','Content-Type':'application/json'})
        response=conn.getresponse(); response.read(); conn.close(); assert response.status == 400, response.status
    print('PASS model selection and invalid request handling')
finally:
    p.terminate(); p.wait(timeout=15)
