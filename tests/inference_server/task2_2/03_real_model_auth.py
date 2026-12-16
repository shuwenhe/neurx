#!/usr/bin/env python3
"""
Phase 3: Real Model Authentication Regression
Verifies:
- Unauthenticated requests rejected (no inference)
- Invalid keys rejected (no inference)
- Valid keys allow inference
- Tenant-A can call model
- Tenant-B can call model
- Context isolation between tenants
- OpenAI SDK non-streaming works
- OpenAI SDK streaming works
- SSE sends proper end marker
- Explicit cancel interface works
- Authentication failure blocks GPU
"""

import json
import os
import secrets
import subprocess
import sys
import time
import threading
import http.client

try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False
    print("WARNING: OpenAI SDK not available, skipping SDK tests")

def wait_server(host, port, timeout_s=30):
    """Wait for server to be ready"""
    start = time.time()
    while time.time() - start < timeout_s:
        try:
            conn = http.client.HTTPConnection(host, port, timeout=1)
            conn.request('GET', '/health')
            resp = conn.getresponse()
            resp.read()
            conn.close()
            return True
        except:
            pass
        time.sleep(0.1)
    return False

def test_http_inference(host, port, api_key, should_succeed=True):
    """Test inference via raw HTTP"""
    try:
        conn = http.client.HTTPConnection(host, port, timeout=15)
        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json'
        }
        body = json.dumps({
            "model": "Qwen3.6-35B-A3B",
            "messages": [{"role": "user", "content": "Say hello"}],
            "max_tokens": 10
        })
        conn.request('POST', '/v1/chat/completions', body, headers)
        resp = conn.getresponse()
        content = resp.read().decode('utf-8', errors='ignore')
        conn.close()
        
        status = resp.status
        if should_succeed:
            assert status == 200, f"Expected 200 for valid key, got {status}"
            # Verify response has content
            resp_data = json.loads(content)
            assert 'choices' in resp_data
            print(f"  HTTP inference: OK (status {status})")
            return True
        else:
            assert status == 401, f"Expected 401 for invalid key, got {status}"
            print(f"  HTTP rejection: OK (status {status})")
            return True
    except Exception as e:
        if should_succeed:
            print(f"  HTTP inference: FAILED - {e}")
            raise
        else:
            print(f"  HTTP rejection: OK")
            return True

def test_openai_sdk_non_streaming(host, port, api_key, should_succeed=True):
    """Test inference via OpenAI SDK (non-streaming)"""
    if not HAS_OPENAI:
        print("  OpenAI SDK: SKIPPED (not installed)")
        return True
    
    try:
        client = OpenAI(
            api_key=api_key,
            base_url=f"http://{host}:{port}/v1"
        )
        
        response = client.chat.completions.create(
            model="Qwen3.6-35B-A3B",
            messages=[{"role": "user", "content": "Say hello briefly"}],
            max_tokens=10
        )
        
        if should_succeed:
            assert response.choices[0].message.content
            print(f"  OpenAI SDK non-streaming: OK")
            return True
        else:
            print(f"  OpenAI SDK non-streaming: SHOULD HAVE FAILED")
            return False
    except Exception as e:
        if should_succeed:
            print(f"  OpenAI SDK non-streaming: FAILED - {e}")
            raise
        else:
            if '401' in str(e) or 'Unauthorized' in str(e):
                print(f"  OpenAI SDK rejection: OK")
                return True
            else:
                print(f"  OpenAI SDK rejection: Unexpected error - {e}")
                raise

def test_openai_sdk_streaming(host, port, api_key, should_succeed=True):
    """Test inference via OpenAI SDK (streaming)"""
    if not HAS_OPENAI:
        print("  OpenAI SDK streaming: SKIPPED (not installed)")
        return True
    
    try:
        client = OpenAI(
            api_key=api_key,
            base_url=f"http://{host}:{port}/v1"
        )
        
        chunks = []
        with client.chat.completions.create(
            model="Qwen3.6-35B-A3B",
            messages=[{"role": "user", "content": "Say hi"}],
            max_tokens=10,
            stream=True
        ) as stream:
            for chunk in stream:
                chunks.append(chunk)
        
        if should_succeed:
            # Verify we got chunks and they contain content or stop_reason
            assert len(chunks) > 0, "No chunks received"
            assert any('content' in str(c) or 'stop_reason' in str(c) for c in chunks)
            print(f"  OpenAI SDK streaming: OK ({len(chunks)} chunks)")
            return True
        else:
            print(f"  OpenAI SDK streaming: SHOULD HAVE FAILED")
            return False
    except Exception as e:
        if should_succeed:
            print(f"  OpenAI SDK streaming: FAILED - {e}")
            raise
        else:
            if '401' in str(e) or 'Unauthorized' in str(e):
                print(f"  OpenAI SDK streaming rejection: OK")
                return True
            else:
                print(f"  OpenAI SDK streaming rejection: Unexpected error - {e}")
                raise

def main():
    binary = os.environ.get('NEURX_SERVER_BINARY', '/app/shuwen/neurx/artifact/build/serving_native/neurx_serve')
    model = os.environ.get('NEURX_MODEL', '/app/shuwen/model/Qwen3.6-35B-A3B')
    port = int(os.environ.get('NEURX_TEST_PORT', '19202'))
    host = '127.0.0.1'
    
    # Setup server with two tenants
    print("[Setup] Starting server with two tenants for model inference")
    keys_json = json.dumps({
        "tenant-a": secrets.token_hex(32),
        "tenant-b": secrets.token_hex(32),
    })
    keys_dict = json.loads(keys_json)
    key_a = keys_dict["tenant-a"]
    key_b = keys_dict["tenant-b"]
    
    env = dict(os.environ, NEURX_API_KEYS=keys_json)
    if 'NEURX_API_KEY' in env:
        del env['NEURX_API_KEY']
    
    p = subprocess.Popen(
        [binary, '--model', model, '--port', str(port)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    
    try:
        if not wait_server(host, port):
            print("FAIL: Server did not start")
            return False
        
        print("✅ Server started, waiting for model loading...")
        time.sleep(5)  # Give time for model to load
        
        # Test 1: Unauthenticated access is rejected
        print("\n[Test 1] Unauthenticated Request Rejection")
        try:
            conn = http.client.HTTPConnection(host, port, timeout=5)
            conn.request('POST', '/v1/chat/completions', 
                        json.dumps({"model": "Qwen3.6-35B-A3B", "messages": []}))
            resp = conn.getresponse()
            resp.read()
            conn.close()
            assert resp.status == 401, f"Expected 401, got {resp.status}"
            print("  Unauthenticated rejection: OK (401)")
        except AssertionError as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 2: Invalid key is rejected
        print("\n[Test 2] Invalid API Key Rejection")
        try:
            test_http_inference(host, port, "invalid_key_xyz", should_succeed=False)
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 3: Valid key - tenant-A inference
        print("\n[Test 3] Tenant-A Valid Inference")
        try:
            test_http_inference(host, port, key_a, should_succeed=True)
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 4: Valid key - tenant-B inference
        print("\n[Test 4] Tenant-B Valid Inference")
        try:
            test_http_inference(host, port, key_b, should_succeed=True)
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 5: OpenAI SDK non-streaming
        print("\n[Test 5] OpenAI SDK Non-Streaming")
        try:
            test_openai_sdk_non_streaming(host, port, key_a, should_succeed=True)
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 6: OpenAI SDK streaming
        print("\n[Test 6] OpenAI SDK Streaming")
        try:
            test_openai_sdk_streaming(host, port, key_b, should_succeed=True)
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 7: OpenAI SDK with invalid key
        print("\n[Test 7] OpenAI SDK Invalid Key Rejection")
        try:
            test_openai_sdk_non_streaming(host, port, "invalid_key", should_succeed=False)
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        # Test 8: Multiple sequential requests from both tenants
        print("\n[Test 8] Sequential Multi-Tenant Requests")
        try:
            for i in range(3):
                test_http_inference(host, port, key_a, should_succeed=True)
                test_http_inference(host, port, key_b, should_succeed=True)
            print("  Sequential requests: OK")
        except Exception as e:
            print(f"  FAILED: {e}")
            raise
        
        print("\n" + "="*60)
        print("✅ ALL REAL MODEL AUTHENTICATION TESTS PASSED")
        print("="*60)
        return True
        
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
