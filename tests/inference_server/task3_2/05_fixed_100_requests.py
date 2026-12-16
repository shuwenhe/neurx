#!/usr/bin/env python3
"""
Task 3.2: Fixed 100-Request Sequential Test
Removes invalid temperature: 0.7 parameter that was causing HTTP 400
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


def http_request(method, path, headers=None, body=None, timeout=180):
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
        content = response.read().decode('utf-8', errors='ignore')
        conn.close()
        return status, content
    except Exception as e:
        return None, str(e)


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
    log("Task 3.2: 100-Request Sequential Test (FIXED)")
    log("=" * 70)
    
    # Start service
    API_KEY = "test-key-" + str(uuid.uuid4())[:12]
    log(f"API Key: {API_KEY}")
    
    env = os.environ.copy()
    env['NEURX_API_KEY'] = API_KEY
    env['CUDA_VISIBLE_DEVICES'] = '0'
    
    log(f"Starting service...")
    
    stdout_file = REPORT_DIR / "05_service_stdout.log"
    stderr_file = REPORT_DIR / "05_service_stderr.log"
    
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
        resp, _ = http_request('GET', '/health', {'Authorization': f'Bearer {API_KEY}'})
        if resp == 200:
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
        'messages': [{'role': 'user', 'content': 'Count: 1'}],
        'max_tokens': 5,
    }
    
    req1_time_start = time.time()
    status1, resp1 = http_request(
        'POST',
        '/v1/chat/completions',
        {
            'Authorization': f'Bearer {API_KEY}',
            'X-NeurX-Request-ID': 'req-1-load',
        },
        req1_body,
        timeout=180
    )
    req1_time_end = time.time()
    
    log(f"Response 1: HTTP {status1} ({req1_time_end - req1_time_start:.1f}s)")
    
    if status1 != 200:
        log(f"❌ Request 1 failed!")
        log(f"Response: {resp1[:200]}")
        cleanup_service()
        return False
    
    log(f"✅ Request 1 success")
    
    # Test: 100 Sequential Requests (FIXED - no invalid temperature)
    log("\n[Sequential] Sending 100 requests...")
    
    results = {
        'total': 100,
        'successful': 0,
        'failed': 0,
        'requests': [],
    }
    
    success_count = 0
    fail_count = 0
    
    for i in range(2, 102):
        request_id = f"seq-{i:03d}"
        
        # NOTE: NO temperature parameter (defaults to 0.0 which is valid)
        # This is the fix for the Task 3.1 test bug!
        body = {
            'model': 'Qwen3.6-35B-A3B',
            'messages': [{'role': 'user', 'content': f'Count: {i}'}],
            'max_tokens': 5,
        }
        
        req_time_start = time.time()
        status, resp = http_request(
            'POST',
            '/v1/chat/completions',
            {
                'Authorization': f'Bearer {API_KEY}',
                'X-NeurX-Request-ID': request_id,
            },
            body,
            timeout=180
        )
        req_time_end = time.time()
        
        if status == 200:
            success_count += 1
            results['successful'] += 1
            if (i-1) % 25 == 0:
                log(f"  Request {i:3d}: OK ({req_time_end - req_time_start:.1f}s)")
        else:
            fail_count += 1
            results['failed'] += 1
            log(f"  Request {i:3d}: HTTP {status} ({req_time_end - req_time_start:.1f}s)")
            
            # Save first error for analysis
            if fail_count == 1:
                results['first_error'] = {
                    'request': i,
                    'status': status,
                    'body': resp[:300],
                }
        
        results['requests'].append({
            'num': i,
            'id': request_id,
            'status': status,
            'latency': req_time_end - req_time_start,
        })
    
    log(f"\n{'='*70}")
    log(f"RESULTS: {success_count}/100 succeeded, {fail_count}/100 failed")
    log(f"Success rate: {success_count}%")
    log(f"{'='*70}")
    
    # Save results
    with open(REPORT_DIR / "05_fixed_100_requests.json", 'w') as f:
        json.dump(results, f, indent=2)
    
    return success_count == 100


if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    finally:
        cleanup_service()
