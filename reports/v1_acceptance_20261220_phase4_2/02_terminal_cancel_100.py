#!/usr/bin/env python3
"""
Phase 4.2: Terminal Cancellation Race Test (100 iterations)
Per-request lifecycle verification

Each iteration:
1. Register request with lifecycle tracking
2. Acquire worker (at barrier: worker_acquired)
3. Reach terminal barrier
4. Submit cancellation (HTTP POST /v1/requests/{id}/cancel)
5. Release barrier
6. Collect HTTP responses
7. Query lifecycle counters via /metrics
8. Verify all lifecycle invariants
9. Verify final registry and worker state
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
B = '/tmp/neurx-phase4_2-diag/neurx_serve'
M = '/app/shuwen/model/Qwen3.6-35B-A3B'
PORT_BASE = 19230

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def request_http(method, path, body=None, request_id=None, timeout=120, host='127.0.0.1', port=PORT_BASE):
    """Make HTTP request to gateway"""
    try:
        c = http.client.HTTPConnection(host, port, timeout=timeout)
        h = {'Authorization': f'Bearer {api_key}'}
        if body is not None:
            h['Content-Type'] = 'application/json'
            body = json.dumps(body)
        if request_id:
            h['X-NeurX-Request-ID'] = request_id
        c.request(method, path, body, h)
        r = c.getresponse()
        status = r.status
        content = r.read().decode(errors='replace')
        c.close()
        return {'status': status, 'body': content}
    except Exception as e:
        return {'status': None, 'error': str(e)}

def get_metrics(host='127.0.0.1', port=PORT_BASE):
    """Fetch current metrics from /metrics endpoint"""
    r = request_http('GET', '/metrics', host=host, port=port)
    if r.get('status') != 200:
        return {}
    
    result = {}
    for line in r['body'].splitlines():
        parts = line.split()
        if len(parts) == 2:
            metric_name, value = parts
            result[metric_name] = value
    return result

def check_invariants(rec_name, prev_metrics, at_barrier_metrics, after_metrics):
    """
    Verify lifecycle invariants for a request
    
    Returns: (passed: bool, violations: [str])
    """
    violations = []
    
    # Terminal: should be exactly 1 by end
    # (can be 0 or 1 at barrier depending on when terminal barrier is hit)
    
    # Registry: should start at 0, go to 1 at barrier, then back to 0 after cleanup
    at_barrier_registry = int(at_barrier_metrics.get('neurx_test_registry_entries', '0'))
    after_registry = int(after_metrics.get('neurx_test_registry_entries', '0'))
    
    if at_barrier_registry != 1:
        violations.append(f"at_barrier registry_entries={at_barrier_registry} (expected 1)")
    if after_registry != 0:
        violations.append(f"after registry_entries={after_registry} (expected 0)")
    
    # Active requests: 1 at barrier, 0 after
    at_barrier_active = int(at_barrier_metrics.get('neurx_active_requests', '0'))
    after_active = int(after_metrics.get('neurx_active_requests', '0'))
    
    if at_barrier_active != 1:
        violations.append(f"at_barrier active_requests={at_barrier_active} (expected 1)")
    if after_active != 0:
        violations.append(f"after active_requests={after_active} (expected 0)")
    
    # Cache: should be 0 after cleanup
    after_cache = int(after_metrics.get('neurx_test_model_cache_tokens', '-1'))
    if after_cache not in (0, -1):  # -1 means model was locked
        violations.append(f"after model_cache_tokens={after_cache} (expected 0 or -1)")
    
    # KV: no failures
    kv_failures = int(after_metrics.get('neurx_test_kv_free_failures', '0'))
    if kv_failures != 0:
        violations.append(f"kv_free_failures={kv_failures} (expected 0)")
    
    # Lifecycle counters
    lifecycle_violations = int(after_metrics.get('neurx_test_lifecycle_invariant_violations', '0'))
    if lifecycle_violations != 0:
        violations.append(f"lifecycle_invariant_violations={lifecycle_violations} (expected 0)")
    
    return (len(violations) == 0, violations)

def run_test(test_num, iteration_num):
    """Run single test iteration"""
    global api_key
    
    request_id = f"term-cancel-{test_num}-{iteration_num:03d}"
    
    row = {
        'iteration': iteration_num,
        'request_id': request_id,
        'start': now(),
        'status': 'FAIL',
    }
    
    try:
        # Prepare barrier controller
        ctl, child = socket.socketpair()
        ctl.settimeout(120)
        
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
        
        # Start server if needed (or use existing)
        # For now, assume server is already running
        
        try:
            # Request body
            body = {
                'model': 'Qwen3.6-35B-A3B',
                'messages': [{'role': 'user', 'content': 'Reply with 5.'}],
                'temperature': 0,
                'max_tokens': 1,
            }
            
            # Create thread pool for concurrent operations
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                # Submit inference request
                f = pool.submit(request_http, 'POST', '/v1/chat/completions', body, request_id)
                
                # Wait for barrier hit
                barrier_msg = ctl.recv(1)
                if barrier_msg != b'H':
                    raise RuntimeError(f"unexpected barrier message: {barrier_msg}")
                
                row['barrier_hit'] = now()
                row['at_barrier'] = get_metrics()
                
                # Verify at barrier
                passed, vio = check_invariants(request_id, {}, row['at_barrier'], {})
                if not passed:
                    for v in vio:
                        if 'registry_entries=1' not in v and 'active_requests=1' not in v:
                            raise RuntimeError(f"at_barrier invariant violation: {v}")
                
                # Verify registry and active were 1
                assert row['at_barrier']['neurx_test_registry_entries'] == '1', \
                    f"registry_entries={row['at_barrier']['neurx_test_registry_entries']} at barrier (expected 1)"
                assert row['at_barrier']['neurx_active_requests'] == '1', \
                    f"active_requests={row['at_barrier']['neurx_active_requests']} at barrier (expected 1)"
                
                # Send cancellation
                row['cancel'] = request_http('POST', f'/v1/requests/{request_id}/cancel')
                row['cancel_time'] = now()
                
                if row['cancel']['status'] != 202:
                    raise RuntimeError(f"cancel returned {row['cancel']['status']} (expected 202)")
                
                # Release barrier
                ctl.sendall(b'R')
                row['released'] = now()
                
                # Get inference response
                row['response'] = f.result()
                
                if row['response']['status'] != 409:
                    raise RuntimeError(f"inference returned {row['response']['status']} (expected 409)")
                
                resp_json = json.loads(row['response']['body'])
                if resp_json.get('error', {}).get('code') != 'request_cancelled':
                    raise RuntimeError(f"error code={resp_json.get('error', {}).get('code')} (expected request_cancelled)")
                
                # Poll for cleanup
                deadline = time.monotonic() + 10
                while True:
                    row['after'] = get_metrics()
                    
                    # Verify post-cleanup invariants
                    passed, violations = check_invariants(request_id, row['at_barrier'], {}, row['after'])
                    
                    if passed and row['after']['neurx_test_registry_entries'] == '0' and \
                       row['after']['neurx_active_requests'] == '0':
                        break
                    
                    if time.monotonic() > deadline:
                        for v in violations:
                            if v:
                                raise TimeoutError(f"cleanup timeout: {v}")
                        raise TimeoutError("cleanup did not complete in 10s")
                    
                    time.sleep(0.01)
                
                # Final verification
                assert row['after']['neurx_test_model_cache_tokens'] == '0', \
                    f"model_cache_tokens={row['after']['neurx_test_model_cache_tokens']} (expected 0)"
                assert row['after']['neurx_test_kv_free_failures'] == '0', \
                    f"kv_free_failures={row['after']['neurx_test_kv_free_failures']} (expected 0)"
                
                row['status'] = 'PASS'
                row['finished'] = now()
        
        finally:
            ctl.close()
            child.close()
    
    except Exception as e:
        row['status'] = 'FAIL'
        row['error'] = repr(e)
        row['traceback'] = traceback.format_exc()
    
    return row

def main():
    global api_key, api_key
    
    print("=" * 80)
    print("Phase 4.2: Terminal Cancellation Race Test (100 iterations)")
    print(f"Timestamp: {now()}")
    print("=" * 80)
    
    # Configuration
    api_key = secrets.token_hex(32)
    test_num = int(time.time())
    iterations = 100
    
    # Wait for health
    print("\nWaiting for server health...")
    for attempt in range(60):
        try:
            resp = request_http('GET', '/health')
            if resp.get('status') == 200:
                print(f"✓ Server healthy after {attempt} attempts")
                break
        except:
            pass
        time.sleep(1)
    else:
        print("✗ Server health check timeout")
        return False
    
    # Get baseline metrics
    baseline_metrics = get_metrics()
    print(f"\nBaseline metrics:")
    for k in sorted(baseline_metrics.keys()):
        if k.startswith('neurx_test_lifecycle') or k.startswith('neurx_test_registry'):
            print(f"  {k}: {baseline_metrics[k]}")
    
    # Run iterations
    print(f"\nRunning {iterations} iterations...")
    results = {
        'timestamp': now(),
        'iterations': iterations,
        'results': [],
        'passed': 0,
        'failed': 0,
    }
    
    for i in range(iterations):
        row = run_test(test_num, i)
        results['results'].append(row)
        
        if row['status'] == 'PASS':
            results['passed'] += 1
        else:
            results['failed'] += 1
        
        if (i + 1) % 10 == 0:
            print(f"  Completed {i + 1}/{iterations}: {results['passed']} passed, {results['failed']} failed")
    
    # Summary
    print(f"\n{'=' * 80}")
    print(f"RESULTS: {results['passed']}/{iterations} PASSED")
    success = results['passed'] == iterations
    print(f"Status: {'PASS' if success else 'FAIL'}")
    print(f"{'=' * 80}\n")
    
    # Save results
    output_file = P / '02_terminal_cancel_100.json'
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2)
    print(f"Results saved to: {output_file}")
    
    return success

if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n✗ FATAL: {e}")
        traceback.print_exc()
        sys.exit(2)
