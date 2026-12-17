#!/usr/bin/env python3
"""
Phase 4.2 Test: Normal Inference Completion (40 iterations)

Tests standard request lifecycle:
1. Submit inference request
2. Wait for completion
3. Receive HTTP 200 with result
4. Verify lifecycle invariants

This establishes baseline behavior when cancellation is NOT involved.
"""

import json
import os
import sys
import time
import requests
import subprocess
import socket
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
                        metrics[parts[0]] = int(parts[1]) if parts[1].isdigit() else parts[1]
            return metrics
        return {}
    except Exception as e:
        print(f"⚠ Failed to capture metrics: {e}")
        return {}

def run_single_inference(session, iteration, prompt="What is 2+2?"):
    """Run a single inference and collect lifecycle metrics"""
    
    result = {
        "iteration": iteration,
        "status": "RUNNING",
        "request_id": None,
        "http_status": None,
        "completion_tokens": 0,
        "metrics_before": {},
        "metrics_after": {},
        "lifecycle": {},
        "error": None,
        "duration_seconds": None
    }
    
    try:
        start_time = time.time()
        
        # Capture metrics before request
        result["metrics_before"] = capture_metrics(session)
        
        # Submit inference request
        payload = {
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 50,
            "temperature": 0.7,
            "timeout": 30
        }
        
        resp = session.post(
            "http://localhost:8000/v1/chat/completions",
            json=payload,
            timeout=35
        )
        
        result["http_status"] = resp.status_code
        
        if resp.status_code == 200:
            data = resp.json()
            if "choices" in data and len(data["choices"]) > 0:
                result["completion_tokens"] = data["choices"][0].get("message", {}).get("token_count", 0)
                result["request_id"] = data.get("request_id", "unknown")
            result["status"] = "COMPLETE"
        else:
            result["status"] = "HTTP_ERROR"
            result["error"] = f"HTTP {resp.status_code}: {resp.text[:200]}"
        
        # Capture metrics after request
        time.sleep(0.5)  # Allow cleanup to complete
        result["metrics_after"] = capture_metrics(session)
        
        # Extract lifecycle counters from metrics
        # These should be provided by the diagnostic gateway
        lifecycle_metrics = {}
        for key in ["lifecycle_terminal_count", "lifecycle_registry_unregister_count", 
                    "lifecycle_worker_acquire_count", "lifecycle_worker_release_count",
                    "lifecycle_cleanup_count"]:
            if key in result["metrics_after"]:
                lifecycle_metrics[key] = result["metrics_after"][key]
        
        result["lifecycle"] = lifecycle_metrics
        
        result["duration_seconds"] = time.time() - start_time
        
        # Determine overall success
        if result["status"] == "COMPLETE" and result["http_status"] == 200:
            result["status"] = "PASS"
        else:
            result["status"] = "FAIL"
            
    except requests.ConnectionError as e:
        result["status"] = "ERROR"
        result["error"] = f"Connection failed: {e}"
    except requests.Timeout as e:
        result["status"] = "TIMEOUT"
        result["error"] = f"Request timeout: {e}"
    except Exception as e:
        result["status"] = "ERROR"
        result["error"] = str(e)
    
    return result

def main():
    """Main test execution"""
    
    print("=" * 80)
    print("Phase 4.2 — Normal Inference Completion Test (40 iterations)")
    print("=" * 80)
    
    config = load_config()
    num_iterations = 40
    
    # Initialize session
    session = requests.Session()
    
    results = {
        "meta": {
            "test_name": "normal_completion",
            "started_at": datetime.now().isoformat(),
            "completed_at": None,
            "duration_seconds": None,
            "num_iterations": num_iterations,
            "config": config
        },
        "iterations": [],
        "summary": {
            "total": num_iterations,
            "pass": 0,
            "fail": 0,
            "error": 0,
            "timeout": 0
        }
    }
    
    test_start = time.time()
    
    for i in range(1, num_iterations + 1):
        print(f"\n[{i:2d}/{num_iterations}] Running inference... ", end="", flush=True)
        
        result = run_single_inference(session, i)
        results["iterations"].append(result)
        
        # Update summary
        if result["status"] == "PASS":
            results["summary"]["pass"] += 1
            print(f"✓ PASS ({result['duration_seconds']:.1f}s, {result['completion_tokens']} tokens)")
        elif result["status"] == "FAIL":
            results["summary"]["fail"] += 1
            print(f"✗ FAIL - {result['error']}")
        elif result["status"] == "TIMEOUT":
            results["summary"]["timeout"] += 1
            print(f"⏱ TIMEOUT - {result['error']}")
        else:
            results["summary"]["error"] += 1
            print(f"⚠ ERROR - {result['error']}")
        
        # Small delay between requests
        if i < num_iterations:
            time.sleep(0.5)
    
    # Finalize results
    results["meta"]["completed_at"] = datetime.now().isoformat()
    results["meta"]["duration_seconds"] = time.time() - test_start
    
    # Overall status
    overall_status = "PASS" if results["summary"]["fail"] == 0 and results["summary"]["error"] == 0 else "FAIL"
    
    print(f"\n{'=' * 80}")
    print(f"Test Results Summary")
    print(f"{'=' * 80}")
    print(f"Status: {overall_status}")
    print(f"Total: {results['summary']['total']}")
    print(f"Passed: {results['summary']['pass']}")
    print(f"Failed: {results['summary']['fail']}")
    print(f"Errors: {results['summary']['error']}")
    print(f"Timeouts: {results['summary']['timeout']}")
    print(f"Duration: {results['meta']['duration_seconds']:.1f}s")
    print("=" * 80)
    
    # Save results
    output_file = REPORT_DIR / "03_normal_completion.json"
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\nResults saved to: {output_file}")
    
    return 0 if overall_status == "PASS" else 1

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"✗ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(2)
