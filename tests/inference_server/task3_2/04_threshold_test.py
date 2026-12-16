#!/usr/bin/env python3
"""
Task 3.2: Find the rapid-fire threshold
How many consecutive requests can be sent without delays?
"""

import http.client
import json
import os
import subprocess
import sys
import time
import uuid
import threading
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


def http_request_no_timeout(method, path, headers=None, body=None):
    """Make HTTP request with no connection timeout, but short read timeout"""
    if headers is None:
        headers = {}
    
    try:
        # Use a very short timeout to detect if requests are being queued
        conn = http.client.HTTPConnection(HOST, PORT, timeout=0.5)
        
        if body:
            headers['Content-Type'] = 'application/json'
            body_str = json.dumps(body) if isinstance(body, dict) else body
            conn.request(method, path, body_str, headers)
        else:
            conn.request(method, path, headers=headers)
        
        response = conn.getresponse()
        status = response.status
        content = response.read(500).decode('utf-8', errors='ignore')  # Read only first 500 bytes
        conn.close()
        
        return status, content
    except Exception as e:
        return None, f"EXCEPTION: {type(e).__name__}"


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
    log("Task 3.2: Rapid-Fire Threshold Test")
    log("=" * 70)
    
    # Start service
    API_KEY = "test-key-" + str(uuid.uuid4())[:12]
    log(f"API Key: {API_KEY}")
    
    env = os.environ.copy()
    env['NEURX_API_KEY'] = API_KEY
    env['CUDA_VISIBLE_DEVICES'] = '0'
    
    log(f"Starting service...")
    
    stdout_file = REPORT_DIR / "04_service_stdout.log"
    stderr_file = REPORT_DIR / "04_service_stderr.log"
    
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
        resp, _ = http_request_no_timeout('GET', '/health', {'Authorization': f'Bearer {API_KEY}'})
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
    
    # Use longer timeout for first request
    conn = http.client.HTTPConnection(HOST, PORT, timeout=180)
    headers = {
        'Authorization': f'Bearer {API_KEY}',
        'X-NeurX-Request-ID': 'req-1-load',
        'Content-Type': 'application/json',
    }
    conn.request('POST', '/v1/chat/completions', json.dumps(req1_body), headers)
    response = conn.getresponse()
    status1 = response.status
    resp1 = response.read().decode('utf-8', errors='ignore')
    conn.close()
    
    log(f"Response 1: HTTP {status1}")
    
    if status1 != 200:
        log(f"❌ Request 1 failed!")
        log(f"Response: {resp1[:200]}")
        cleanup_service()
        return False
    
    log(f"✅ Request 1 success")
    
    # Test: Rapid-fire 50 requests in a loop, with minimal delay
    log("\n[Rapid-Fire] Sending 50 requests in tight loop...")
    
    results = []
    failures = []
    success_count = 0
    fail_count = 0
    timeout_count = 0
    
    for i in range(2, 52):
        request_id = f"req-{i}"
        
        body = {
            'model': 'Qwen3.6-35B-A3B',
            'messages': [{'role': 'user', 'content': f'Count: {i}'}],
            'max_tokens': 5,
        }
        
        status, resp = http_request_no_timeout(
            'POST',
            '/v1/chat/completions',
            {
                'Authorization': f'Bearer {API_KEY}',
                'X-NeurX-Request-ID': request_id,
            },
            body,
        )
        
        if status == 200:
            success_count += 1
            results.append((i, 'OK'))
        elif status == 400:
            fail_count += 1
            results.append((i, 'HTTP400'))
            if not failures:  # Save first failure details
                failures.append((i, status, resp[:300]))
        elif status is None:
            timeout_count += 1
            results.append((i, 'TIMEOUT'))
        else:
            fail_count += 1
            results.append((i, f'HTTP{status}'))
        
        # Print progress every 10 requests
        if i % 10 == 1:
            log(f"  ... Sent {i-1} requests")
    
    log(f"\nResults:")
    log(f"  Success: {success_count}/50")
    log(f"  HTTP 400: {fail_count}")
    log(f"  Timeouts: {timeout_count}")
    
    if failures:
        log(f"\nFirst failure:")
        log(f"  Request {failures[0][0]}: HTTP {failures[0][1]}")
        log(f"  Response: {failures[0][2]}")
    
    # Save results
    with open(REPORT_DIR / "04_threshold_test_results.json", 'w') as f:
        json.dump(results, f)
    
    return success_count > 40  # Pass if most succeed


if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    finally:
        cleanup_service()
