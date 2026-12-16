#!/usr/bin/env python3
"""
Task 3.2 Phase 1: Raw HTTP Debug
Capture the actual raw HTTP request/response for debugging
"""

import socket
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


def raw_http_request(request_line_and_headers, body=None):
    """Send raw HTTP request and capture response"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((HOST, PORT))
        
        # Send headers
        sock.sendall(request_line_and_headers.encode('utf-8'))
        
        # Send body if provided
        if body:
            if isinstance(body, dict):
                body = json.dumps(body)
            if isinstance(body, str):
                body = body.encode('utf-8')
            sock.sendall(body)
        
        # Receive response
        response = b""
        while True:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response += chunk
            except:
                break
        
        sock.close()
        return response.decode('utf-8', errors='ignore')
    
    except Exception as e:
        return f"ERROR: {str(e)}"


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
    log("Task 3.2 Phase 1: Raw HTTP Debug")
    log("=" * 70)
    
    # Start service
    API_KEY = "test-key-" + str(uuid.uuid4())[:12]
    log(f"API Key: {API_KEY}")
    
    env = os.environ.copy()
    env['NEURX_API_KEY'] = API_KEY
    env['CUDA_VISIBLE_DEVICES'] = '0'
    
    log(f"Starting service...")
    
    stdout_file = REPORT_DIR / "02_service_stdout.log"
    stderr_file = REPORT_DIR / "02_service_stderr.log"
    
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
        resp = raw_http_request(
            f"GET /health HTTP/1.1\r\n"
            f"Host: {HOST}:{PORT}\r\n"
            f"Authorization: Bearer {API_KEY}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        )
        if "200" in resp:
            log("✅ /health OK")
            break
        time.sleep(1)
    else:
        log("❌ /health timeout")
        cleanup_service()
        return False
    
    # Request 1: Trigger model load
    log("\n[Request 1] Triggering model load (first inference)...")
    
    req1_body = json.dumps({
        'model': 'Qwen3.6-35B-A3B',
        'messages': [{'role': 'user', 'content': 'Count: 1'}],
        'max_tokens': 5,
    })
    
    req1_headers = (
        f"POST /v1/chat/completions HTTP/1.1\r\n"
        f"Host: {HOST}:{PORT}\r\n"
        f"Authorization: Bearer {API_KEY}\r\n"
        f"X-NeurX-Request-ID: req-1-load\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(req1_body)}\r\n"
        f"Connection: close\r\n"
        f"\r\n"
    )
    
    req1_time_start = time.time()
    resp1_raw = raw_http_request(req1_headers, req1_body)
    req1_time_end = time.time()
    
    # Save response
    with open(REPORT_DIR / "02_request_1_response.txt", 'w') as f:
        f.write(resp1_raw)
    
    # Parse status
    resp1_status = "UNKNOWN"
    if "HTTP/" in resp1_raw:
        resp1_status = resp1_raw.split('\n')[0]
    
    log(f"Response 1: {resp1_status} ({req1_time_end - req1_time_start:.1f}s)")
    
    if "200" not in resp1_raw:
        log(f"❌ Request 1 failed!")
        cleanup_service()
        return False
    
    log(f"✅ Request 1 success")
    
    # Wait a moment
    time.sleep(1)
    
    # Request 2: First sequential request (THE BUG)
    log("\n[Request 2] First sequential request...")
    
    req2_body = json.dumps({
        'model': 'Qwen3.6-35B-A3B',
        'messages': [{'role': 'user', 'content': 'Count: 2'}],
        'max_tokens': 5,
    })
    
    req2_headers = (
        f"POST /v1/chat/completions HTTP/1.1\r\n"
        f"Host: {HOST}:{PORT}\r\n"
        f"Authorization: Bearer {API_KEY}\r\n"
        f"X-NeurX-Request-ID: req-2-seq\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(req2_body)}\r\n"
        f"Connection: close\r\n"
        f"\r\n"
    )
    
    req2_time_start = time.time()
    resp2_raw = raw_http_request(req2_headers, req2_body)
    req2_time_end = time.time()
    
    # Save response
    with open(REPORT_DIR / "02_request_2_response.txt", 'w') as f:
        f.write(resp2_raw)
    
    # Parse status
    resp2_status = "UNKNOWN"
    if "HTTP/" in resp2_raw:
        resp2_status = resp2_raw.split('\n')[0]
    
    log(f"Response 2: {resp2_status} ({req2_time_end - req2_time_start:.1f}s)")
    
    # Print first 500 chars
    log(f"\nFull Response 2 (first 500 chars):")
    log(resp2_raw[:500])
    
    if "400" in resp2_raw:
        log(f"\n🔴 HTTP 400 DETECTED")
        # Extract error body
        if "\r\n\r\n" in resp2_raw:
            body_start = resp2_raw.find("\r\n\r\n") + 4
            error_body = resp2_raw[body_start:]
            log(f"\nError body:\n{error_body}")
            
            with open(REPORT_DIR / "02_error_message.json", 'w') as f:
                f.write(error_body)
        return True
    else:
        log(f"\n✅ Request 2 succeeded unexpectedly")
        return False


if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    finally:
        cleanup_service()
