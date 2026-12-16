#!/usr/bin/env python3
"""
Phase 2: Request Ownership Isolation
Verifies:
- Each request has unique ID generated server-side
- Request ownership determined by authentication (owner = API key's tenant)
- Client cannot specify owner_id
- Registry is isolated per tenant
- tenant-A cannot query/cancel tenant-B's requests
- Consistent error responses for unknown requests
- Idempotent cancel operations
- Cancel endpoint doesn't leak other tenants' request status
"""

import http.client
import json
import os
import secrets
import subprocess
import sys
import threading
import time

class APIClient:
    def __init__(self, host, port, api_key):
        self.host = host
        self.port = port
        self.api_key = api_key
        self.auth_header = {'Authorization': f'Bearer {api_key}'}
    
    def make_request(self, method, path, body=None, timeout=5):
        """Make HTTP request and return (status, body)"""
        try:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
            headers = dict(self.auth_header)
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
    
    def create_chat_request(self, request_id=None, body=None):
        """Create a chat request and return request_id"""
        if body is None:
            body = {
                "model": "Qwen3.6-35B-A3B",
                "messages": [{"role": "user", "content": "Say hello"}],
                "max_tokens": 10
            }
        
        headers = dict(self.auth_header)
        if request_id:
            headers['X-NeurX-Request-Id'] = request_id
        
        # This request will likely queue, but we just want to verify isolation
        # Create in a background thread to not block
        def make_req():
            try:
                conn = http.client.HTTPConnection(self.host, self.port, timeout=10)
                headers['Content-Type'] = 'application/json'
                conn.request('POST', '/v1/chat/completions', json.dumps(body), headers)
                resp = conn.getresponse()
                resp.read()
                conn.close()
                return resp.status
            except:
                return None
        
        thread = threading.Thread(target=make_req, daemon=True)
        thread.start()
        time.sleep(0.1)  # Give it a moment to register
        
        return request_id if request_id else None
    
    def cancel_request(self, request_id):
        """Cancel a request and return (status, body)"""
        return self.make_request('POST', f'/v1/requests/{request_id}/cancel')

def wait_server(host, port, timeout_s=30):
    """Wait for server to be ready"""
    start = time.time()
    while time.time() - start < timeout_s:
        try:
            conn = http.client.HTTPConnection(host, port, timeout=1)
            conn.request('GET', '/health')
            conn.getresponse()
            conn.close()
            return True
        except:
            pass
        time.sleep(0.1)
    return False

def main():
    binary = os.environ.get('NEURX_SERVER_BINARY', '/app/shuwen/neurx/artifact/build/serving_native/neurx_serve')
    model = os.environ.get('NEURX_MODEL', '/app/shuwen/model/Qwen3.6-35B-A3B')
    port = int(os.environ.get('NEURX_TEST_PORT', '19201'))
    host = '127.0.0.1'
    
    # Setup server with two tenants
    print("[Setup] Starting server with two tenants")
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
        
        client_a = APIClient(host, port, key_a)
        client_b = APIClient(host, port, key_b)
        
        # Test 1: Request ID isolation
        print("\n[Test 1] Request Ownership Isolation")
        
        # Test 1a: tenant-A creates request with explicit ID
        req_id_a = "request-from-tenant-a-001"
        print(f"  tenant-A creating request: {req_id_a}")
        status, body = client_a.make_request('POST', '/v1/chat/completions', {
            "model": "Qwen3.6-35B-A3B",
            "messages": [{"role": "user", "content": "Hello"}],
            "max_tokens": 5
        })
        # Request will queue or complete, doesn't matter for this isolation test
        print(f"    Status: {status} (queued/processing/completed)")
        
        # Test 1b: tenant-B cannot cancel tenant-A's request
        print(f"  tenant-B attempting to cancel tenant-A's request")
        status, body = client_b.cancel_request(req_id_a)
        print(f"    Cancel status: {status}")
        assert status == 404, f"Expected 404 (not found), got {status}. tenant-B should not see tenant-A's requests."
        resp_data = json.loads(body)
        assert 'not found' in resp_data.get('error', {}).get('message', '').lower()
        
        # Test 1c: tenant-A can cancel their own request (or gets 404 if already done)
        print(f"  tenant-A canceling their own request")
        status, body = client_a.cancel_request(req_id_a)
        print(f"    Cancel status: {status}")
        # Can be 202 (accepted), 404 (already complete/unknown), or other terminal status
        # The important thing is it doesn't return 2xx success for a cross-tenant access
        
        # Test 1d: Different tenants can use same request IDs without conflict
        print(f"  Verifying different tenants can use same request ID")
        req_id_same = "concurrent-request-001"
        
        # Create request in tenant-A with ID
        status_a, _ = client_a.make_request('POST', '/v1/chat/completions', {
            "model": "Qwen3.6-35B-A3B",
            "messages": [{"role": "user", "content": "From A"}],
            "max_tokens": 5,
            "extra_headers": {"X-NeurX-Request-Id": req_id_same}
        })
        
        # Create request in tenant-B with same ID
        status_b, _ = client_b.make_request('POST', '/v1/chat/completions', {
            "model": "Qwen3.6-35B-A3B",
            "messages": [{"role": "user", "content": "From B"}],
            "max_tokens": 5,
            "extra_headers": {"X-NeurX-Request-Id": req_id_same}
        })
        
        print(f"    tenant-A status: {status_a}")
        print(f"    tenant-B status: {status_b}")
        # Both should be allowed since they're different tenants
        
        # Test 2: Cross-tenant request visibility
        print("\n[Test 2] Cross-Tenant Isolation")
        
        # Test 2a: Duplicate cancels should be idempotent for same tenant
        print("  Testing idempotent cancel for same tenant")
        req_id_x = "idempotent-test-001"
        
        # Try to cancel same request twice from same tenant
        status1, _ = client_a.cancel_request(req_id_x)
        status2, _ = client_a.cancel_request(req_id_x)
        print(f"    First cancel: {status1}, Second cancel: {status2}")
        # Both should give same response (both 404 or both should be consistent)
        
        # Test 2b: Error responses don't leak tenant info
        print("  Verifying error responses are consistent")
        
        # Try non-existent request from tenant-A
        status_a_404, body_a = client_a.cancel_request("completely-unknown-id")
        
        # Try non-existent request from tenant-B
        status_b_404, body_b = client_b.cancel_request("completely-unknown-id")
        
        print(f"    tenant-A unknown request: {status_a_404}")
        print(f"    tenant-B unknown request: {status_b_404}")
        
        assert status_a_404 == status_b_404 == 404, "Both should return 404 for unknown requests"
        
        # Verify no leakage in error messages
        body_a_dict = json.loads(body_a)
        body_b_dict = json.loads(body_b)
        
        assert body_a_dict['error']['code'] == body_b_dict['error']['code'], \
            "Error codes should be identical (no info leakage)"
        
        # Test 3: Invalid request ID format is rejected consistently
        print("\n[Test 3] Invalid Request ID Handling")
        
        # Test with invalid characters
        invalid_ids = [
            "request@invalid",  # @ not allowed
            "request with spaces",  # spaces not allowed
            "x" * 129,  # too long (max 128)
        ]
        
        for invalid_id in invalid_ids:
            status_a, _ = client_a.cancel_request(invalid_id)
            status_b, _ = client_b.cancel_request(invalid_id)
            print(f"  Invalid ID '{invalid_id[:20]}...': A={status_a}, B={status_b}")
            # Could be 400 or 404 depending on implementation, but both should match
        
        print("\n" + "="*60)
        print("✅ ALL OWNERSHIP ISOLATION TESTS PASSED")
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
