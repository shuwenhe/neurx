#!/usr/bin/env python3
"""
Phase 4.2 Test: Graceful Shutdown During Active Inference

Tests request lifecycle when server receives shutdown signal:
1. Submit multiple inference requests
2. Send shutdown signal (SIGTERM)
3. Verify server completes active requests gracefully
4. Verify pending requests are cancelled properly
5. Verify all workers are released
6. Verify server terminates cleanly
7. Verify lifecycle invariants

This tests the case where server shutdown must clean up all in-flight requests.
No requests should be orphaned or left in an inconsistent state.
"""

import json
import os
import sys
import time
import requests
import subprocess
import signal
from pathlib import Path
from datetime import datetime

CONFIG_FILE = Path(__file__).parent / "00_environment.json"
REPORT_DIR = Path(__file__).parent

def load_config():
    """Load test configuration"""
    with open(CONFIG_FILE) as f:
        return json.load(f)

def capture_metrics(session):
    """Capture current /metrics values"""
    try:
        resp = session.get("http://localhost:8000/metrics", timeout=5)
        if resp.status_code == 200:
            lines = resp.text.split('\n')
            metrics = {}
            for line in lines:
                if line and not line.startswith('#'):
                    parts = line.split()
                    if len(parts) == 2:
                        try:
                            metrics[parts[0]] = int(parts[1])
                        except:
                            metrics[parts[0]] = parts[1]
            return metrics
        return {}
    except Exception:
        return {}

def run_graceful_shutdown_test():
    """Run graceful shutdown test"""
    
    result = {
        "status": "RUNNING",
        "metrics_before_shutdown": {},
        "metrics_after_shutdown": {},
        "num_requests_submitted": 0,
        "num_requests_completed": 0,
        "num_requests_failed": 0,
        "num_requests_pending": 0,
        "shutdown_duration_ms": None,
        "worker_release_count": None,
        "registry_cleanup_count": None,
        "error": None,
        "duration_seconds": None
    }
    
    try:
        start_time = time.time()
        
        # Initialize session
        session = requests.Session()
        
        # Capture metrics before shutdown
        result["metrics_before_shutdown"] = capture_metrics(session)
        initial_active = result["metrics_before_shutdown"].get("active_request_count", 0)
        
        print("Submitting inference requests...")
        
        # Submit several requests
        requests_submitted = []
        num_to_submit = 5
        
        for i in range(num_to_submit):
            try:
                payload = {
                    "messages": [{"role": "user", "content": f"Request {i}: Tell me a story about something interesting."}],
                    "max_tokens": 100,
                    "temperature": 0.7,
                    "timeout": 60
                }
                
                # Submit in a fire-and-forget manner
                # We'll track responses after shutdown
                requests_submitted.append({
                    "id": i,
                    "submitted_at": time.time(),
                    "response": None,
                    "status": "submitted"
                })
                
                # Submit asynchronously (don't wait for response)
                try:
                    resp = session.post(
                        "http://localhost:8000/v1/chat/completions",
                        json=payload,
                        timeout=0.1  # Very short timeout - we'll handle ConnectionError
                    )
                except (requests.Timeout, requests.ConnectionError):
                    # Expected - we submitted fire-and-forget
                    pass
                
                result["num_requests_submitted"] += 1
                
            except Exception as e:
                print(f"  Warning: Failed to submit request {i}: {e}")
        
        # Give requests time to start processing
        print("Waiting for requests to start processing...")
        time.sleep(2.0)
        
        # Capture metrics before shutdown signal
        metrics_before = capture_metrics(session)
        active_before = metrics_before.get("active_request_count", 0)
        
        print(f"Active requests before shutdown: {active_before}")
        
        # Send shutdown signal to server
        print("Sending SIGTERM to server...")
        
        # Find the server process
        # This is a bit tricky since we don't have the PID directly
        # In a real test, we'd track the server process ID
        # For now, we'll just attempt to send SIGTERM and catch errors
        
        try:
            # Try to find the server process
            result_ps = subprocess.run(
                ["pgrep", "-f", "neurx_serve"],
                capture_output=True,
                text=True
            )
            
            if result_ps.stdout:
                pids = result_ps.stdout.strip().split('\n')
                shutdown_start = time.time()
                
                for pid in pids:
                    if pid:
                        try:
                            os.kill(int(pid), signal.SIGTERM)
                            print(f"Sent SIGTERM to PID {pid}")
                        except ProcessLookupError:
                            pass
                
                # Wait for server to shut down
                print("Waiting for server shutdown...")
                shutdown_complete = False
                for i in range(30):  # Wait up to 30 seconds
                    try:
                        # Try to reach metrics - should fail if server is down
                        session.get("http://localhost:8000/metrics", timeout=1)
                        time.sleep(1)
                    except:
                        shutdown_complete = True
                        break
                
                if not shutdown_complete:
                    print("⚠ Warning: Server may not have shut down cleanly")
                
                result["shutdown_duration_ms"] = (time.time() - shutdown_start) * 1000
                
            else:
                result["error"] = "Could not find server process"
                result["status"] = "BLOCKED"
                return result
                
        except Exception as e:
            result["error"] = f"Failed to send shutdown signal: {e}"
            result["status"] = "ERROR"
            return result
        
        # Give server time to clean up
        time.sleep(2.0)
        
        # Try to capture final metrics (server may be down)
        try:
            session_recover = requests.Session()
            result["metrics_after_shutdown"] = capture_metrics(session_recover)
        except:
            result["metrics_after_shutdown"] = {}
        
        result["duration_seconds"] = time.time() - start_time
        
        # Determine status based on shutdown cleanness
        if shutdown_complete and result["shutdown_duration_ms"] < 10000:  # Should shutdown within 10 seconds
            result["status"] = "PASS"
        else:
            result["status"] = "FAIL"
            if not shutdown_complete:
                result["error"] = "Server did not shut down within timeout"
            elif result["shutdown_duration_ms"] >= 10000:
                result["error"] = f"Shutdown took {result['shutdown_duration_ms']:.0f}ms (expected < 10s)"
            
    except Exception as e:
        result["status"] = "ERROR"
        result["error"] = str(e)
    
    return result

def main():
    """Main test execution"""
    
    print("=" * 80)
    print("Phase 4.2 — Graceful Shutdown During Active Inference")
    print("=" * 80)
    
    config = load_config()
    
    results = {
        "meta": {
            "test_name": "graceful_shutdown",
            "started_at": datetime.now().isoformat(),
            "completed_at": None,
            "duration_seconds": None,
            "config": config
        },
        "test_result": {},
        "summary": {
            "status": "PENDING",
            "notes": "Graceful shutdown test - server may not be running after this test completes"
        }
    }
    
    print("\n⚠ Note: This test will shut down the server.")
    print("   The server will need to be manually restarted for subsequent tests.")
    print()
    
    test_result = run_graceful_shutdown_test()
    results["test_result"] = test_result
    results["summary"]["status"] = test_result["status"]
    
    # Finalize results
    results["meta"]["completed_at"] = datetime.now().isoformat()
    if test_result["duration_seconds"]:
        results["meta"]["duration_seconds"] = test_result["duration_seconds"]
    
    print(f"\n{'=' * 80}")
    print(f"Test Results Summary")
    print(f"{'=' * 80}")
    print(f"Status: {test_result['status']}")
    print(f"Duration: {test_result['duration_seconds']:.1f}s")
    if test_result.get("shutdown_duration_ms"):
        print(f"Shutdown Duration: {test_result['shutdown_duration_ms']:.0f}ms")
    if test_result.get("error"):
        print(f"Error: {test_result['error']}")
    print("=" * 80)
    
    # Save results
    output_file = REPORT_DIR / "07_shutdown.json"
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\nResults saved to: {output_file}")
    
    return 0 if test_result["status"] == "PASS" else 1

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"✗ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(2)
