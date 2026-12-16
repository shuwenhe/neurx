#!/usr/bin/env python3
"""
Task 3.2 Phase 1: Capture Full HTTP 400 Response
Minimal diagnostic to get exact error message from second request
"""

import http.client
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

BINARY = "/app/shuwen/neurx/artifact/build/serving_native/neurx_serve"
MODEL = "/app/shuwen/model/Qwen3.6-35B-A3B"
PORT = 19201
HOST = "127.0.0.1"
REPORT_DIR = Path("/app/shuwen/neurx/reports/v1_acceptance_20261216_task3_2")

SERVICE_PROCESS = None
API_KEY = None


def log(msg):
    ts = datetime.now().isoformat()
    print(f"[{ts}] {msg}")


def http_request_debug(method, path, headers=None, body=None, timeout=30):
    """Make HTTP request and capture full response"""
    if headers is None:
        headers = {}
    
    try:
        conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
        
        if body:
            headers['Content-Type'] = 'application/json'
            body_str = json.dumps(body) if isinstance(body, dict) else body
            conn.request(method, path, body_str, headers)
        else:
            conn.request(method, path, headers=headers)
        
        response = conn.getresponse()
        status = response.status
        headers_dict = dict(response.getheaders())
        content = response.read().decode('utf-8', errors='ignore')
        conn.close()
        
        return {
            'status': status,
            'headers': headers_dict,
            'body': content,
            'body_parsed': None,
        }
    except Exception as e:
        return {
            'status': None,
            'headers': {},
            'body': str(e),
            'error': str(e),
        }


def cleanup_service():
    global SERVICE_PROCESS
    if SERVICE_PROCESS and SERVICE_PROCESS.poll() is None:
        log(f"Stopping service (PID {SERVICE_PROCESS.pid})...")
        SERVICE_PROCESS.terminate()
        try:
            SERVICE_PROCESS.wait(timeout=5)
        except subprocess.TimeoutExpired:
            SERVICE_PROCESS.kill()
            SERVICE_PROCESS.wait()


def main():
    global SERVICE_PROCESS, API_KEY
    
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    
    log("=" * 70)
    log("Task 3.2 Phase 1: HTTP 400 Error Diagnosis")
    log("=" * 70)
    
    # Start service
    API_KEY = "test-key-" + str(uuid.uuid4())[:12]
    log(f"API Key: {API_KEY}")
    
    env = os.environ.copy()
    env['NEURX_API_KEY'] = API_KEY
    env['CUDA_VISIBLE_DEVICES'] = '0'
    
    log(f"Starting service...")
    
    stdout_file = REPORT_DIR / "01_service_stdout.log"
    stderr_file = REPORT_DIR / "01_service_stderr.log"
    
    with open(stdout_file, 'w') as stdout_fh, open(stderr_file, 'w') as stderr_fh:
        SERVICE_PROCESS = subprocess.Popen(
            [BINARY, '--model', MODEL, '--port', str(PORT)],
            env=env,
            stdout=stdout_fh,
            stderr=stderr_fh,
        )
    
    log(f"Service PID: {SERVICE_PROCESS.pid}")
    
    # Wait for /health
    log("Waiting for /health...")
    start = time.time()
    while time.time() - start < 60:
        resp = http_request_debug('GET', '/health', {'Authorization': f'Bearer {API_KEY}'})
        if resp['status'] == 200:
            log("✅ /health OK")
            break
        time.sleep(1)
    else:
        log("❌ /health timeout")
        cleanup_service()
        return False
    
    # Request 1: Trigger model load
    log("\n[Request 1] Triggering model load...")
    
    req1_body = {
        'model': 'Qwen3.6-35B-A3B',
        'messages': [
            {'role': 'user', 'content': 'Count: 1'}
        ],
        'max_tokens': 5,
    }
    
    req1_time_start = time.time()
    resp1 = http_request_debug(
        'POST',
        '/v1/chat/completions',
        {
            'Authorization': f'Bearer {API_KEY}',
            'X-NeurX-Request-ID': 'req-1-model-load',
        },
        req1_body,
        timeout=180
    )
    req1_time_end = time.time()
    
    log(f"Response 1: HTTP {resp1['status']} ({req1_time_end - req1_time_start:.1f}s)")
    if resp1['status'] != 200:
        log(f"❌ Request 1 failed!")
        log(f"Response body:\n{resp1['body'][:500]}")
        cleanup_service()
        return False
    
    # Parse response
    try:
        resp1_data = json.loads(resp1['body'])
        resp1['body_parsed'] = resp1_data
        log(f"✅ Request 1 success")
        log(f"   Model output: {resp1_data['choices'][0]['message']['content']}")
    except:
        log(f"❌ Failed to parse response 1")
        cleanup_service()
        return False
    
    # Wait a moment
    time.sleep(1)
    
    # Check /ready
    log("\nChecking /ready...")
    resp_ready = http_request_debug('GET', '/ready', {'Authorization': f'Bearer {API_KEY}'})
    log(f"Response: HTTP {resp_ready['status']}")
    
    # Request 2: First sequential request (THE BUG)
    log("\n[Request 2] First sequential request (SHOULD WORK, but gets HTTP 400)...")
    
    req2_body = {
        'model': 'Qwen3.6-35B-A3B',
        'messages': [
            {'role': 'user', 'content': 'Count: 2'}
        ],
        'max_tokens': 5,
    }
    
    req2_time_start = time.time()
    resp2 = http_request_debug(
        'POST',
        '/v1/chat/completions',
        {
            'Authorization': f'Bearer {API_KEY}',
            'X-NeurX-Request-ID': 'req-2-sequential',
        },
        req2_body,
        timeout=30
    )
    req2_time_end = time.time()
    
    log(f"Response 2: HTTP {resp2['status']} ({req2_time_end - req2_time_start:.1f}s)")
    
    if resp2['status'] == 400:
        log(f"\n🔴 HTTP 400 DETECTED - Full Response:")
        log(f"Status: {resp2['status']}")
        log(f"Headers: {resp2['headers']}")
        log(f"Body:\n{resp2['body']}")
        
        try:
            resp2_data = json.loads(resp2['body'])
            log(f"\nParsed Error:")
            log(json.dumps(resp2_data, indent=2))
            resp2['body_parsed'] = resp2_data
        except:
            log(f"Could not parse as JSON")
    else:
        log(f"Response: {resp2['body'][:200]}")
    
    # Request 3: Try again with different ID
    log("\n[Request 3] Third request with different ID...")
    
    req3_body = {
        'model': 'Qwen3.6-35B-A3B',
        'messages': [
            {'role': 'user', 'content': 'Count: 3'}
        ],
        'max_tokens': 5,
    }
    
    req3_time_start = time.time()
    resp3 = http_request_debug(
        'POST',
        '/v1/chat/completions',
        {
            'Authorization': f'Bearer {API_KEY}',
            'X-NeurX-Request-ID': 'req-3-different',
        },
        req3_body,
        timeout=30
    )
    req3_time_end = time.time()
    
    log(f"Response 3: HTTP {resp3['status']} ({req3_time_end - req3_time_start:.1f}s)")
    
    # Save all responses
    log("\n" + "=" * 70)
    log("Saving diagnostic results...")
    
    diagnostic = {
        'request_1': {
            'id': 'req-1-model-load',
            'status': resp1['status'],
            'body': resp1['body'][:500] if resp1['status'] == 200 else resp1['body'],
            'parsed': resp1.get('body_parsed'),
            'latency': req1_time_end - req1_time_start,
            'purpose': 'Model load trigger',
        },
        'request_2': {
            'id': 'req-2-sequential',
            'status': resp2['status'],
            'body': resp2['body'],
            'parsed': resp2.get('body_parsed'),
            'latency': req2_time_end - req2_time_start,
            'purpose': 'First sequential (THE BUG)',
            'error': resp2.get('error'),
        },
        'request_3': {
            'id': 'req-3-different',
            'status': resp3['status'],
            'body': resp3['body'][:300],
            'latency': req3_time_end - req3_time_start,
            'purpose': 'Second sequential',
        },
    }
    
    with open(REPORT_DIR / "01_http_diagnostic.json", 'w') as f:
        json.dump(diagnostic, f, indent=2)
    
    log(f"Results saved to {REPORT_DIR}/01_http_diagnostic.json")
    
    # Verdict
    if resp2['status'] == 400 and resp2.get('body_parsed'):
        log(f"\n✅ CAPTURED HTTP 400 ERROR")
        log(f"Error Code: {resp2['body_parsed'].get('error', {}).get('code', 'unknown')}")
        log(f"Error Message: {resp2['body_parsed'].get('error', {}).get('message', 'unknown')}")
        return True
    else:
        log(f"\n⚠️ Did not get expected HTTP 400")
        return False
    
    return True


if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    finally:
        cleanup_service()
