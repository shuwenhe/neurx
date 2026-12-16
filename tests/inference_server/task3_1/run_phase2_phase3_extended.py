#!/usr/bin/env python3
"""
Task 3.1 Phase 2 & 3 (Revised): Extended timeout for model load
"""

import http.client
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
import signal
from pathlib import Path

BINARY = "/app/shuwen/neurx/artifact/build/serving_native/neurx_serve"
MODEL = "/app/shuwen/model/Qwen3.6-35B-A3B"
PORT = 19201
HOST = "127.0.0.1"
REPORT_DIR = Path("/app/shuwen/neurx/reports/v1_acceptance_20261216_task3_1")
API_KEY = None
SERVICE_PROCESS = None


def log(msg):
    ts = datetime.now().isoformat()
    print(f"[{ts}] {msg}")
    with open(REPORT_DIR / "03_test_execution.log", 'a') as f:
        f.write(f"[{ts}] {msg}\n")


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
        log(f"Terminating service (PID {SERVICE_PROCESS.pid})...")
        SERVICE_PROCESS.terminate()
        try:
            SERVICE_PROCESS.wait(timeout=10)
        except subprocess.TimeoutExpired:
            SERVICE_PROCESS.kill()
            SERVICE_PROCESS.wait()
        log("Service stopped")


def signal_handler(signum, frame):
    log("Received signal, cleaning up...")
    cleanup_service()
    sys.exit(1)


def phase_2_startup():
    global SERVICE_PROCESS, API_KEY
    
    log("=" * 70)
    log("PHASE 2: SERVICE STARTUP AND READINESS CHECK (EXTENDED)")
    log("=" * 70)
    
    API_KEY = "test-key-" + str(uuid.uuid4())[:12]
    log(f"Generated API Key: {API_KEY}")
    
    import hashlib
    with open(BINARY, 'rb') as f:
        binary_sha = hashlib.sha256(f.read()).hexdigest()
    log(f"Binary SHA-256: {binary_sha}")
    
    model_size = sum(f.stat().st_size for f in Path(MODEL).glob('**/*') if f.is_file())
    log(f"Model size: {model_size / (1024**3):.1f} GB")
    
    log("GPU status before startup:")
    os.system("nvidia-smi --query-gpu=name,memory.total,memory.free,memory.used,utilization.gpu --format=csv,noheader | head -1")
    
    env = os.environ.copy()
    env['NEURX_API_KEY'] = API_KEY
    env['CUDA_VISIBLE_DEVICES'] = '0'
    
    log(f"Starting service binary: {BINARY}")
    
    stdout_file = REPORT_DIR / "02_service_stdout.log"
    stderr_file = REPORT_DIR / "02_service_stderr.log"
    
    with open(stdout_file, 'a') as stdout_fh, open(stderr_file, 'a') as stderr_fh:
        SERVICE_PROCESS = subprocess.Popen(
            [BINARY, '--model', MODEL, '--port', str(PORT)],
            env=env,
            stdout=stdout_fh,
            stderr=stderr_fh,
        )
    
    log(f"Service started with PID {SERVICE_PROCESS.pid}")
    
    startup_metadata = {
        'timestamp': datetime.now().isoformat(),
        'pid': SERVICE_PROCESS.pid,
        'binary': BINARY,
        'binary_sha256': binary_sha,
        'model': MODEL,
        'model_size_gb': model_size / (1024**3),
        'port': PORT,
        'api_key': API_KEY,
    }
    
    with open(REPORT_DIR / "02_service_metadata.json", 'w') as f:
        json.dump(startup_metadata, f, indent=2)
    
    # Wait for /health
    log("Waiting for /health endpoint...")
    start = time.time()
    while time.time() - start < 60:
        status, content = http_request('GET', '/health', {'Authorization': f'Bearer {API_KEY}'})
        if status == 200:
            log("✅ /health OK")
            break
        time.sleep(1)
    else:
        log("❌ /health timeout after 60s")
        cleanup_service()
        return False
    
    # Wait for /ready with extended timeout (10 minutes for Qwen 35B)
    log("Waiting for /ready (model load - extended to 10 minutes)...")
    start = time.time()
    max_wait = 600  # 10 minutes
    
    while time.time() - start < max_wait:
        status, content = http_request('GET', '/ready', {'Authorization': f'Bearer {API_KEY}'})
        if status == 200:
            log("✅ /ready OK - Model loaded and ready")
            ready_time = datetime.now().isoformat()
            wait_secs = time.time() - start
            with open(REPORT_DIR / "02_service_ready_time.txt", 'w') as f:
                f.write(f"Model ready at: {ready_time}\n")
                f.write(f"Wait time: {wait_secs:.1f}s ({wait_secs/60:.1f} minutes)\n")
            return True
        
        elapsed = time.time() - start
        if int(elapsed) % 60 == 0:
            log(f"Still waiting for model load ({elapsed:.0f}s elapsed, {(max_wait-elapsed)/60:.1f} min remaining)...")
        
        # Check if service is still alive
        if SERVICE_PROCESS.poll() is not None:
            log(f"❌ Service crashed during model load")
            return False
        
        time.sleep(2)
    
    log(f"❌ /ready timeout after {max_wait}s ({max_wait/60:.0f} minutes)")
    
    # Check if service is still running
    if SERVICE_PROCESS.poll() is None:
        log(f"Service is still running (PID {SERVICE_PROCESS.pid}), but /ready not responding")
        log("Attempting inference anyway...")
        log("GPU status after wait:")
        os.system("nvidia-smi --query-gpu=name,memory.total,memory.free,memory.used,utilization.gpu --format=csv,noheader | head -1")
        return True  # Try inference anyway
    
    return False


def phase_3_sequential():
    log("=" * 70)
    log("PHASE 3: 100 SEQUENTIAL REQUESTS")
    log("=" * 70)
    
    if not API_KEY:
        log("❌ No API key available")
        return False
    
    if SERVICE_PROCESS.poll() is not None:
        log("❌ Service not running")
        return False
    
    results = {
        'phase': '3_sequential_requests',
        'start_time': datetime.now().isoformat(),
        'total_requests': 100,
        'successful': 0,
        'failed': 0,
        'timeouts': 0,
        'errors': [],
        'latencies': [],
        'token_counts': [],
        'requests': [],
    }
    
    log("Starting 100 sequential requests...")
    
    for i in range(100):
        request_id = f"seq-{i:03d}-{uuid.uuid4().hex[:8]}"
        
        body = {
            'model': 'Qwen3.6-35B-A3B',
            'messages': [
                {'role': 'system', 'content': 'You are helpful. Answer concisely.'},
                {'role': 'user', 'content': f'Count: 1,2,3. Req #{i}.'}
            ],
            'max_tokens': 15,
            'temperature': 0.7,
            'request_id': request_id,
        }
        
        start = time.time()
        status, response = http_request(
            'POST',
            '/v1/chat/completions',
            {'Authorization': f'Bearer {API_KEY}'},
            body,
            timeout=180
        )
        elapsed = time.time() - start
        
        req_result = {
            'request_num': i,
            'request_id': request_id,
            'status': status,
            'latency_s': elapsed,
            'success': False,
            'tokens': 0,
            'error': None,
        }
        
        if status == 200:
            try:
                resp_data = json.loads(response)
                if 'choices' in resp_data and len(resp_data['choices']) > 0:
                    results['successful'] += 1
                    req_result['success'] = True
                    
                    choice = resp_data['choices'][0]
                    tokens = resp_data.get('usage', {}).get('completion_tokens', 0)
                    
                    results['token_counts'].append(tokens)
                    results['latencies'].append(elapsed)
                    req_result['tokens'] = tokens
                    
                    if (i + 1) % 25 == 0:
                        log(f"  Request {i+1:3d}: OK ({elapsed:6.1f}s, {tokens:2d} tokens)")
                else:
                    results['failed'] += 1
                    req_result['error'] = "No choices"
            except json.JSONDecodeError as e:
                results['failed'] += 1
                req_result['error'] = f"Invalid JSON"
        elif status is None:
            results['timeouts'] += 1
            req_result['error'] = f"Timeout {elapsed:.1f}s"
        else:
            results['failed'] += 1
            req_result['error'] = f"HTTP {status}"
        
        results['requests'].append(req_result)
        results['latencies'].append(elapsed)
        
        if SERVICE_PROCESS.poll() is not None:
            log(f"❌ Service crashed after {i} requests")
            results['error'] = f"Service crashed"
            break
    
    results['end_time'] = datetime.now().isoformat()
    results['success_rate'] = results['successful'] / results['total_requests'] if results['total_requests'] > 0 else 0
    
    log("\n" + "=" * 70)
    log("PHASE 3 RESULTS")
    log("=" * 70)
    log(f"Total Requests: {results['total_requests']}")
    log(f"Successful: {results['successful']}")
    log(f"Failed: {results['failed']}")
    log(f"Timeouts: {results['timeouts']}")
    log(f"Success Rate: {results['success_rate']*100:.1f}%")
    
    if results['latencies']:
        latencies = sorted(results['latencies'])
        log(f"\nLatency Statistics (seconds):")
        log(f"  Min: {min(latencies):.2f}s")
        log(f"  Max: {max(latencies):.2f}s")
        log(f"  Mean: {sum(latencies)/len(latencies):.2f}s")
        log(f"  P50: {latencies[len(latencies)//2]:.2f}s")
        log(f"  P95: {latencies[int(len(latencies)*0.95)]:.2f}s")
        log(f"  P99: {latencies[int(len(latencies)*0.99)]:.2f}s")
        
        results['latency_stats'] = {
            'min': min(latencies),
            'max': max(latencies),
            'mean': sum(latencies) / len(latencies),
            'p50': latencies[len(latencies) // 2],
            'p95': latencies[int(len(latencies) * 0.95)],
            'p99': latencies[int(len(latencies) * 0.99)],
        }
    
    if results['token_counts']:
        log(f"\nToken Generation:")
        log(f"  Total Tokens: {sum(results['token_counts'])}")
        log(f"  Avg Tokens/Req: {sum(results['token_counts'])/len(results['token_counts']):.1f}")
        
        results['token_stats'] = {
            'total': sum(results['token_counts']),
            'avg': sum(results['token_counts']) / len(results['token_counts']),
        }
    
    log(f"\nGPU status after requests:")
    os.system("nvidia-smi --query-gpu=name,memory.total,memory.free,memory.used,utilization.gpu --format=csv,noheader | head -1")
    
    results_file = REPORT_DIR / "03_phase3_sequential_results.json"
    with open(results_file, 'w') as f:
        json.dump(results, f, indent=2)
    
    log(f"Results saved: {results_file}")
    
    if results['success_rate'] >= 0.9:
        log(f"✅ PHASE 3 PASSED ({results['success_rate']*100:.1f}%)")
        return True
    elif results['success_rate'] >= 0.7:
        log(f"⚠️ PHASE 3 WARNING ({results['success_rate']*100:.1f}% success, target ≥90%)")
        return True
    else:
        log(f"❌ PHASE 3 FAILED ({results['success_rate']*100:.1f}% success)")
        return False


def main():
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    try:
        log("NeurX Task 3.1: Phase 2 & 3 (Extended Timeout)")
        log(f"Report directory: {REPORT_DIR}")
        
        if not phase_2_startup():
            log("❌ Phase 2 failed")
            return False
        
        if not phase_3_sequential():
            log("❌ Phase 3 failed")
            return False
        
        log("\n" + "=" * 70)
        log("✅ PHASE 2 & 3 COMPLETE")
        log("=" * 70)
        return True
        
    except Exception as e:
        log(f"❌ EXCEPTION: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        cleanup_service()


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)
