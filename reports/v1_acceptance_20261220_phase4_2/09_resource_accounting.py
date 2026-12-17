#!/usr/bin/env python3
"""
Phase 4.2 — Resource Accounting Summary

Aggregates lifecycle metrics across all test scenarios and produces:
1. Per-test resource consumption statistics
2. Cross-test invariant verification
3. Total resource tracking
4. Anomaly detection

Requires that all test result JSON files exist.
"""

import json
import sys
from pathlib import Path
from datetime import datetime
from collections import defaultdict

REPORT_DIR = Path(__file__).parent

def load_test_results(test_names):
    """Load all test result files"""
    
    results = {}
    
    for test_name in test_names:
        file_mapping = {
            "terminal_cancel": "02_terminal_cancel_100_v2.json",
            "normal_completion": "03_normal_completion.json",
            "queued_cancellation": "04_queued_cancellation.json",
            "active_cancellation": "05_active_cancellation.json",
            "disconnect": "06_disconnect.json",
            "shutdown": "07_shutdown.json",
            "negative_controls": "08_negative_controls.json"
        }
        
        file_path = REPORT_DIR / file_mapping.get(test_name)
        
        if file_path and file_path.exists():
            try:
                with open(file_path) as f:
                    results[test_name] = json.load(f)
            except Exception as e:
                print(f"⚠ Failed to load {test_name}: {e}")
                results[test_name] = None
        else:
            print(f"⚠ Test file not found: {file_mapping.get(test_name)}")
            results[test_name] = None
    
    return results

def extract_lifecycle_data(test_results):
    """Extract lifecycle metrics from test results"""
    
    lifecycle_data = {
        "total_requests": 0,
        "total_terminal_transitions": 0,
        "total_registry_operations": 0,
        "total_worker_acquire": 0,
        "total_worker_release": 0,
        "total_cleanup": 0,
        "tests": {}
    }
    
    for test_name, result in test_results.items():
        if result is None:
            continue
        
        test_data = {
            "status": result.get("meta", {}).get("status", "UNKNOWN"),
            "num_iterations": result.get("meta", {}).get("num_iterations", 1),
            "passed": result.get("summary", {}).get("pass", 0),
            "failed": result.get("summary", {}).get("fail", 0),
            "lifecycle_metrics": {}
        }
        
        # Collect lifecycle metrics from iterations
        total_terminal = 0
        total_unregister = 0
        total_worker_acq = 0
        total_worker_rel = 0
        total_cleanup = 0
        
        iterations = result.get("iterations", [])
        if iterations:
            for iteration in iterations:
                lifecycle = iteration.get("lifecycle", {})
                total_terminal += lifecycle.get("lifecycle_terminal_count", 0)
                total_unregister += lifecycle.get("lifecycle_registry_unregister_count", 0)
                total_worker_acq += lifecycle.get("lifecycle_worker_acquire_count", 0)
                total_worker_rel += lifecycle.get("lifecycle_worker_release_count", 0)
                total_cleanup += lifecycle.get("lifecycle_cleanup_count", 0)
        
        test_data["lifecycle_metrics"] = {
            "terminal_transitions": total_terminal,
            "registry_operations": total_unregister,
            "worker_acquire": total_worker_acq,
            "worker_release": total_worker_rel,
            "cleanup_completions": total_cleanup
        }
        
        lifecycle_data["tests"][test_name] = test_data
        lifecycle_data["total_requests"] += test_data["num_iterations"]
        lifecycle_data["total_terminal_transitions"] += total_terminal
        lifecycle_data["total_registry_operations"] += total_unregister
        lifecycle_data["total_worker_acquire"] += total_worker_acq
        lifecycle_data["total_worker_release"] += total_worker_rel
        lifecycle_data["total_cleanup"] += total_cleanup
    
    return lifecycle_data

def verify_invariants(lifecycle_data):
    """Verify lifecycle invariants across all tests"""
    
    invariants = {
        "terminal_state": {
            "description": "Every request should have exactly 1 terminal transition",
            "expected": lambda ld: ld["total_terminal_transitions"] == ld["total_requests"],
            "actual": None,
            "status": "UNKNOWN"
        },
        "registry_symmetry": {
            "description": "Registered requests should have exactly 1 unregistration",
            "expected": lambda ld: ld["total_registry_operations"] == ld["total_requests"],
            "actual": None,
            "status": "UNKNOWN"
        },
        "worker_symmetry": {
            "description": "Worker acquire and release should be matched",
            "expected": lambda ld: ld["total_worker_acquire"] == ld["total_worker_release"],
            "actual": None,
            "status": "UNKNOWN"
        }
    }
    
    # Verify each invariant
    for key, inv in invariants.items():
        try:
            if inv["expected"](lifecycle_data):
                inv["status"] = "PASS"
            else:
                inv["status"] = "FAIL"
        except Exception as e:
            inv["status"] = "ERROR"
            inv["error"] = str(e)
    
    return invariants

def generate_summary(test_results, lifecycle_data, invariants):
    """Generate comprehensive summary"""
    
    summary = {
        "meta": {
            "generated_at": datetime.now().isoformat(),
            "total_tests": len([t for t in test_results.values() if t is not None]),
            "phase": "4.2",
            "objective": "Verify exactly-once lifecycle invariants across all test scenarios"
        },
        "test_summary": {},
        "lifecycle_accounting": lifecycle_data,
        "invariant_verification": invariants,
        "overall_status": "PASS"
    }
    
    # Compile test summary
    for test_name, result in test_results.items():
        if result is None:
            summary["test_summary"][test_name] = {"status": "BLOCKED", "reason": "File not found"}
        else:
            status = result.get("meta", {}).get("status", result.get("summary", {}).get("status", "UNKNOWN"))
            passed = result.get("summary", {}).get("pass", 0)
            failed = result.get("summary", {}).get("fail", 0)
            total = result.get("summary", {}).get("total", result.get("meta", {}).get("num_iterations", 0))
            
            summary["test_summary"][test_name] = {
                "status": status,
                "passed": passed,
                "failed": failed,
                "total": total
            }
            
            # Update overall status
            if status != "PASS" and summary["overall_status"] == "PASS":
                summary["overall_status"] = "FAIL"
    
    # Overall invariant status
    if any(inv["status"] != "PASS" for inv in invariants.values()):
        summary["overall_status"] = "FAIL"
    
    return summary

def main():
    """Main execution"""
    
    print("=" * 80)
    print("Phase 4.2 — Resource Accounting Summary")
    print("=" * 80)
    print()
    
    # List of test scenarios
    test_names = [
        "terminal_cancel",
        "normal_completion",
        "queued_cancellation",
        "active_cancellation",
        "disconnect",
        "shutdown",
        "negative_controls"
    ]
    
    print("Loading test results...")
    test_results = load_test_results(test_names)
    
    # Count how many tests are available
    available_tests = sum(1 for r in test_results.values() if r is not None)
    print(f"Loaded {available_tests}/{len(test_names)} test results")
    print()
    
    if available_tests == 0:
        print("✗ No test results found. Run the tests first.")
        return 1
    
    # Extract lifecycle data
    print("Extracting lifecycle metrics...")
    lifecycle_data = extract_lifecycle_data(test_results)
    
    # Verify invariants
    print("Verifying lifecycle invariants...")
    invariants = verify_invariants(lifecycle_data)
    
    # Generate summary
    print("Generating summary...")
    summary = generate_summary(test_results, lifecycle_data, invariants)
    
    # Print summary
    print()
    print("=" * 80)
    print("Resource Accounting Summary")
    print("=" * 80)
    print()
    
    print(f"Total Tests: {summary['meta']['total_tests']}")
    print(f"Total Requests: {lifecycle_data['total_requests']}")
    print()
    
    print("Lifecycle Counts:")
    print(f"  Terminal Transitions: {lifecycle_data['total_terminal_transitions']}")
    print(f"  Registry Unregistrations: {lifecycle_data['total_registry_operations']}")
    print(f"  Worker Acquisitions: {lifecycle_data['total_worker_acquire']}")
    print(f"  Worker Releases: {lifecycle_data['total_worker_release']}")
    print(f"  Cleanup Completions: {lifecycle_data['total_cleanup']}")
    print()
    
    print("Invariant Status:")
    for key, inv in invariants.items():
        status_sym = "✓" if inv["status"] == "PASS" else "✗"
        print(f"  {status_sym} {inv['description']}")
        print(f"    Status: {inv['status']}")
    print()
    
    print("Test Results:")
    for test_name, test_summary in summary["test_summary"].items():
        status_sym = "✓" if test_summary["status"] == "PASS" else "✗" if test_summary["status"] == "FAIL" else "○"
        passed = test_summary.get("passed", 0)
        total = test_summary.get("total", 0)
        print(f"  {status_sym} {test_name}: {test_summary['status']} ({passed}/{total})")
    print()
    
    print("=" * 80)
    print(f"Overall Status: {summary['overall_status']}")
    print("=" * 80)
    print()
    
    # Save summary
    output_file = REPORT_DIR / "09_resource_accounting.json"
    with open(output_file, 'w') as f:
        json.dump(summary, f, indent=2)
    
    print(f"Summary saved to: {output_file}")
    
    return 0 if summary["overall_status"] == "PASS" else 1

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"✗ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(2)
