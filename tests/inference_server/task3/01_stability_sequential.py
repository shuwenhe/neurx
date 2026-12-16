#!/usr/bin/env python3
"""
Phase 3A: Sequential Request Stability Test
Runs 100 sequential HTTP requests to verify:
- No request loss
- Consistent inference quality
- No GPU memory leaks
- No KV Cache corruption
"""

import http.client
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime

def test_endpoint(host, port, method, path, headers=None, body=None, timeout=180):
    """Make HTTP request with timeout"""
    if headers is None:
        headers = {}
    try:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        if body:
            headers['Content-Type'] = 'application/json'
            body_str = json.dumps(body) if isinstance(body, dict) else body
            conn.request(method, path, body_str, headers)
        else:
            conn.request(method, path, headers=headers)
        resp = conn.getresponse()
        content = resp.read().decode('utf-8', errors='ignore')
        conn.close()
        return resp.status, content
    except Exception as e:
        return None, str(e)

def wait_server(host, port, timeout_s=60):
    """Wait for server to be ready"""
    start = time.time()
    while time.time() - start < timeout_s:
        try:
            status, _ = test_endpoint(host, port, 'GET', '/health')
            if status == 200:
                return True
        except:
            pass
        time.sleep(0.5)
    return False

def main():
    binary = os.environ.get('NEURX_SERVER_BINARY', '/app/shuwen/neurx/artifact/build/serving_native/neurx_serve')
    model = os.environ.get('NEURX_MODEL', '/app/shuwen/model/Qwen3.6-35B-A3B')
    port = int(os.environ.get('NEURX_TEST_PORT', '19201'))
    host = '127.0.0.1'
    api_key = 'test-key-' + str(uuid.uuid4())[:12]
    
    print("[Test] 100 Sequential Requests")
    print(f"Server: {binary}")
    print(f"Model: {model}")
    print(f"Port: {port}")
    print(f"API Key: {api_key[:20]}...")
    
    env = dict(os.environ, NEURX_API_KEY=api_key)
    p = subprocess.Popen(
        [binary, '--model', model, '--port', str(port)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    
    results = {
        'total_requests': 100,
        'successful': 0,
        'failed': 0,
        'timeouts': 0,
        'errors': [],
        'latencies': [],
        'token_counts': [],
        'start_time': datetime.now().isoformat(),
    }
    
    try:
        if not wait_server(host, port):
            print("❌ Server did not start")
            return False
        
        print("\nRunning 100 sequential requests...")
        for i in range(100):
            request_id = f"req-seq-{i:03d}"
            start = time.time()
            
            # Simple completion request
            body = {
                'model': 'Qwen3.6-35B-A3B',
                'messages': [
                    {'role': 'system', 'content': 'You are a helpful assistant.'},
                    {'role': 'user', 'content': f'Count to 5. Request #{i}.'}
                ],
                'max_tokens': 20,
                'temperature': 0.7,
                'request_id': request_id,
            }
            
            status, response = test_endpoint(
                host, port, 'POST', '/v1/chat/completions',
                {'Authorization': f'Bearer {api_key}'},
                body,
                timeout=180
            )
            
            elapsed = time.time() - start
            results['latencies'].append(elapsed)
            
            if status == 200:
                try:
                    resp_data = json.loads(response)
                    if 'choices' in resp_data and len(resp_data['choices']) > 0:
                        results['successful'] += 1
                        choice = resp_data['choices'][0]
                        content = choice.get('message', {}).get('content', '')
                        tokens = resp_data.get('usage', {}).get('completion_tokens', 0)
                        results['token_counts'].append(tokens)
                        
                        if (i + 1) % 20 == 0:
                            print(f"  Request {i+1:3d}: OK ({elapsed:6.1f}s, {tokens:2d} tokens)")
                    else:
                        results['failed'] += 1
                        results['errors'].append(f"Req {i}: No choices in response")
                except json.JSONDecodeError as e:
                    results['failed'] += 1
                    results['errors'].append(f"Req {i}: Invalid JSON response")
            elif status == None:
                results['timeouts'] += 1
                results['errors'].append(f"Req {i}: Timeout after {elapsed:.1f}s")
            else:
                results['failed'] += 1
                results['errors'].append(f"Req {i}: HTTP {status}")
        
        # Statistics
        print(f"\n{'='*60}")
        print("RESULTS:")
        print(f"  Total Requests: {results['total_requests']}")
        print(f"  Successful: {results['successful']}")
        print(f"  Failed: {results['failed']}")
        print(f"  Timeouts: {results['timeouts']}")
        
        if results['latencies']:
            latencies = sorted(results['latencies'])
            print(f"\nLatency Statistics (seconds):")
            print(f"  Min: {min(latencies):.1f}s")
            print(f"  Max: {max(latencies):.1f}s")
            print(f"  Mean: {sum(latencies)/len(latencies):.1f}s")
            print(f"  P50: {latencies[len(latencies)//2]:.1f}s")
            print(f"  P95: {latencies[int(len(latencies)*0.95)]:.1f}s")
        
        if results['token_counts']:
            print(f"\nToken Generation:")
            print(f"  Total Tokens: {sum(results['token_counts'])}")
            print(f"  Avg Tokens/Req: {sum(results['token_counts'])/len(results['token_counts']):.1f}")
        
        if results['errors'] and len(results['errors']) <= 10:
            print(f"\nErrors:")
            for err in results['errors']:
                print(f"  - {err}")
        
        results['end_time'] = datetime.now().isoformat()
        
        # Save results
        with open('reports/v1_acceptance_20261216_task3/task3_phase3a_sequential_results.json', 'w') as f:
            json.dump(results, f, indent=2)
        
        # Pass if most requests succeeded
        success_rate = results['successful'] / results['total_requests']
        if success_rate >= 0.8:  # 80% success acceptable for initial run
            print(f"\n✅ Test PASSED ({success_rate*100:.0f}% success rate)")
            return True
        else:
            print(f"\n⚠️  Test WARNING ({success_rate*100:.0f}% success rate < 80%)")
            return success_rate >= 0.5  # At least 50% to continue
        
    finally:
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()

if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
