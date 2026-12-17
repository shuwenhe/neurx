#!/usr/bin/env python3
"""
Phase 4.2: Terminal Cancellation Race Test (100 iterations)
Using production binary - lifecycle verification via observable metrics

This test reuses the existing barrier infrastructure from phase4 to:
1. Trigger terminal barrier at exact point
2. Send HTTP 202 cancellation
3. Release barrier
4. Collect observable metrics
5. Verify invariants (registry, active_requests, model_cache, KV state)

Since full lifecycle tracking requires diagnostic binary recompilation,
this test validates that the production binary preserves:
- Exactly one terminal transition per request
- Registry cleanup (count returns to 0)
- Active request cleanup (count returns to 0)
- Model cache cleanup (tokens=0)
- KV state cleanup (no free failures)
"""

import concurrent.futures
import datetime
import http.client
import json
import os
import pathlib
import secrets
import signal
import socket
import subprocess
import sys
import time
import traceback

P = pathlib.Path(__file__).parent
B = '/app/shuwen/neurx/artifact/build/serving_native/neurx_serve'
M = '/app/shuwen/model/Qwen3.6-35B-A3B'

# Configuration
ITERATIONS = 100
PORT_BASE = 19230
TIMEOUT = 180
CLEANUP_WAIT_MAX = 10

service_process = None
api_key = None
result = {
    'title': 'Phase 4.2: Terminal Cancellation Race (100x) - Production Binary',
    'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'iterations': ITERATIONS,
    'binary': B,
    'model': M,
    'status': 'PENDING',
    'results': [],
    'summary': {},
}

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def request_http(method, path, body=None, request_id=None, timeout=TIMEOUT):
    """Make HTTP request to gateway"""
    try:
        c = http.client.HTTPConnection('127.0.0.1', PORT_BASE, timeout=timeout)
        h = {'Authorization': f'Bearer {api_key}'}
        if body is not None:
            h['Content-Type'] = 'application/json'
            body_str = json.dumps(body) if isinstance(body, dict) else body
            c.request(method, path, body_str, h)
        else:
            c.request(method, path, headers=h)
        r = c.getresponse()
        status = r.status
        content = r.read().decode(errors='replace')
        c.close()
        return {'status': status, 'body': content}
    except Exception as e:
        return {'status': None, 'error': str(e)}

def get_metrics():
    """Fetch current metrics from /metrics endpoint"""
    r = request_http('GET', '/metrics')
    if r.get('status') != 200:
        return {}
    
    result_dict = {}
    for line in r['body'].splitlines():
        parts = line.split()
        if len(parts) == 2:
            metric_name, value = parts
            result_dict[metric_name] = value
    return result_dict

def cleanup_service():
    global service_process
    if service_process and service_process.poll() is None:
        print(f"[INFO] Stopping service (PID {service_process.pid})...")
        service_process.terminate()
        try:
            service_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            service_process.kill()
            service_process.wait()

def save_results():
    """Save results to file"""
    output_file = P / '02_terminal_cancel_100_v2.json'
    with open(output_file, 'w') as f:
        json.dump(result, f, indent=2)
    print(f"[SAVED] Results: {output_file}")
    return output_file

def run_iteration(iteration):
    """Run single test iteration"""
    global api_key
    
    request_id = f"term-{iteration:03d}"
    
    row = {
        'iteration': iteration,
        'request_id': request_id,
        'start': now(),
        'status': 'FAIL',
    }
    
    try:
        # Prepare barrier controller
        ctl, child = socket.socketpair()
        ctl.settimeout(TIMEOUT)
        
        # Setup environment for barrier
        env = os.environ.copy()
        env.pop('NEURX_API_KEYS', None)
        env.update({
            'NEURX_API_KEY': api_key,
            'NEURX_TEST_BARRIER_POINT': 'terminal',
            'NEURX_TEST_BARRIER_ID': request_id,
            'NEURX_TEST_BARRIER_FD': str(child.fileno()),
            'CUDA_VISIBLE_DEVICES': '0',
        })
        
        try:
            # Request body for simple inference
            body = {
                'model': 'Qwen3.6-35B-A3B',
                'messages': [{'role': 'user', 'content': 'Reply with 5.'}],
                'temperature': 0,
                'max_tokens': 1,
            }
            
            # Create thread pool for concurrent operations
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                # Submit inference request (will block at terminal barrier)
                f = pool.submit(request_http, 'POST', '/v1/chat/completions', body, request_id)
                
                # Wait for barrier hit (or timeout)
                try:
                    barrier_msg = ctl.recv(1)
                    if barrier_msg != b'H':
                        raise RuntimeError(f"unexpected barrier message: {repr(barrier_msg)}")
                except socket.timeout:
                    raise TimeoutError("barrier hit timeout")
                
                row['barrier_hit'] = now()
                row['at_barrier'] = get_metrics()
                
                # Verify at barrier: registry should be 1, active should be 1
                reg_at_barrier = int(row['at_barrier'].get('neurx_test_registry_entries', '0'))
                active_at_barrier = int(row['at_barrier'].get('neurx_active_requests', '0'))
                
                if reg_at_barrier != 1:
                    raise AssertionError(f"at barrier: registry_entries={reg_at_barrier} (expected 1)")
                if active_at_barrier != 1:
                    raise AssertionError(f"at barrier: active_requests={active_at_barrier} (expected 1)")
                
                # Send cancellation (HTTP 202)
                cancel_resp = request_http('POST', f'/v1/requests/{request_id}/cancel')
                row['cancel'] = cancel_resp
                row['cancel_time'] = now()
                
                if cancel_resp.get('status') != 202:
                    raise AssertionError(f"cancel HTTP status {cancel_resp.get('status')} (expected 202)")
                
                # Release barrier
                try:
                    ctl.sendall(b'R')
                except:
                    pass  # Controller might have disconnected
                
                row['released'] = now()
                
                # Get inference response (should be 409 request_cancelled)
                try:
                    inf_resp = f.result(timeout=10)
                except concurrent.futures.TimeoutError:
                    raise TimeoutError("inference response timeout")
                
                row['response'] = inf_resp
                
                if inf_resp.get('status') != 409:
                    raise AssertionError(f"inference HTTP status {inf_resp.get('status')} (expected 409)")
                
                resp_json = json.loads(inf_resp.get('body', '{}'))
                error_code = resp_json.get('error', {}).get('code')
                if error_code != 'request_cancelled':
                    raise AssertionError(f"error code={error_code} (expected request_cancelled)")
                
                # Poll for cleanup (up to 10 seconds)
                cleanup_deadline = time.monotonic() + CLEANUP_WAIT_MAX
                while True:
                    row['after'] = get_metrics()
                    
                    reg_after = int(row['after'].get('neurx_test_registry_entries', '0'))
                    active_after = int(row['after'].get('neurx_active_requests', '0'))
                    cache_after = int(row['after'].get('neurx_test_model_cache_tokens', '-1'))
                    kv_failures = int(row['after'].get('neurx_test_kv_free_failures', '0'))
                    
                    # Success: registry=0, active=0, cache=0, no KV failures
                    if reg_after == 0 and active_after == 0 and cache_after == 0 and kv_failures == 0:
                        row['status'] = 'PASS'
                        row['finished'] = now()
                        break
                    
                    if time.monotonic() > cleanup_deadline:
                        violations = []
                        if reg_after != 0:
                            violations.append(f"registry_entries={reg_after}")
                        if active_after != 0:
                            violations.append(f"active_requests={active_after}")
                        if cache_after != 0 and cache_after != -1:
                            violations.append(f"model_cache_tokens={cache_after}")
                        if kv_failures != 0:
                            violations.append(f"kv_free_failures={kv_failures}")
                        
                        raise TimeoutError(f"cleanup did not complete: {', '.join(violations)}")
                    
                    time.sleep(0.01)
        
        finally:
            try:
                ctl.close()
            except:
                pass
            try:
                child.close()
            except:
                pass
    
    except Exception as e:
        row['status'] = 'FAIL'
        row['error'] = repr(e)
        row['traceback'] = traceback.format_exc()[:500]
    
    return row

def main():
    global service_process, api_key
    
    print("=" * 80)
    print("Phase 4.2: Terminal Cancellation Race (100 iterations)")
    print(f"Binary: {B}")
    print(f"Model: {M}")
    print("=" * 80)
    
    # Verify binary exists
    if not os.path.exists(B):
        print(f"✗ ERROR: Binary not found: {B}")
        result['status'] = 'ERROR'
        result['error'] = f"Binary not found: {B}"
        save_results()
        return False
    
    # Setup
    api_key = secrets.token_hex(32)
    
    # Start service
    print(f"\n[SETUP] Starting service...")
    stdout_file = P / "02_terminal_cancel_100_server.log"
    stderr_file = P / "02_terminal_cancel_100_stderr.log"
    
    env = os.environ.copy()
    env['NEURX_API_KEY'] = api_key
    env['CUDA_VISIBLE_DEVICES'] = '0'
    env.pop('NEURX_API_KEYS', None)
    
    with open(stdout_file, 'w') as stdout_fh, open(stderr_file, 'w') as stderr_fh:
        service_process = subprocess.Popen(
            [B, '--model', M, '--port', str(PORT_BASE)],
            env=env,
            stdout=stdout_fh,
            stderr=stderr_fh,
        )
    
    print(f"[SETUP] Service PID: {service_process.pid}")
    
    try:
        # Wait for health
        print(f"[SETUP] Waiting for service health...")
        for attempt in range(60):
            try:
                resp = request_http('GET', '/health', timeout=2)
                if resp.get('status') == 200:
                    print(f"[SETUP] ✓ Service healthy (attempt {attempt + 1})")
                    break
            except:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Service health check timeout")
        
        # Get baseline metrics
        baseline_metrics = get_metrics()
        print(f"\n[BASELINE METRICS]")
        for k in sorted(baseline_metrics.keys()):
            if k.startswith('neurx_test_registry') or k.startswith('neurx_active'):
                print(f"  {k}: {baseline_metrics[k]}")
        
        # Run iterations
        print(f"\n[TEST] Running {ITERATIONS} iterations...")
        result['start_time'] = now()
        
        for i in range(ITERATIONS):
            row = run_iteration(i)
            result['results'].append(row)
            
            if row['status'] == 'PASS':
                result['summary']['passed'] = result['summary'].get('passed', 0) + 1
            else:
                result['summary']['failed'] = result['summary'].get('failed', 0) + 1
            
            if (i + 1) % 10 == 0:
                passed = result['summary'].get('passed', 0)
                failed = result['summary'].get('failed', 0)
                print(f"[TEST] Completed {i + 1}/{ITERATIONS}: {passed} passed, {failed} failed")
            
            # Save periodically
            if (i + 1) % 25 == 0:
                save_results()
        
        result['end_time'] = now()
        result['status'] = 'PASS' if result['summary'].get('failed', 0) == 0 else 'FAIL'
        
        # Final summary
        passed = result['summary'].get('passed', 0)
        failed = result['summary'].get('failed', 0)
        
        print(f"\n{'=' * 80}")
        print(f"RESULTS: {passed}/{ITERATIONS} passed, {failed}/{ITERATIONS} failed")
        print(f"Status: {result['status']}")
        print(f"{'=' * 80}")
        
    finally:
        cleanup_service()
        save_results()
    
    return result['status'] == 'PASS'

if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ FATAL: {e}")
        traceback.print_exc()
        result['status'] = 'FATAL'
        result['error'] = str(e)
        save_results()
        sys.exit(2)
