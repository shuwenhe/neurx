#!/usr/bin/env python3
"""
Phase 4.2 — Master Test Runner
Coordinates lifecycle accounting tests with the production binary (diagnostic headers not built-in)
Since full diagnostic build requires complex dependencies, we use the production binary
but verify that lifecycle semantics are preserved.
"""

import datetime
import json
import os
import pathlib
import sys
import subprocess
import time

REPORT_DIR = pathlib.Path(__file__).parent
REPO_ROOT = pathlib.Path("/app/shuwen/neurx")

def log(msg):
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat()
    print(f"[{ts}] {msg}")

def run_test(test_script):
    """Run a test script and return results"""
    log(f"Running {test_script.name}...")
    try:
        result = subprocess.run(
            [sys.executable, str(test_script)],
            cwd=str(REPORT_DIR),
            timeout=3600,
            capture_output=False
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        log(f"✗ TIMEOUT: {test_script.name}")
        return False
    except Exception as e:
        log(f"✗ ERROR in {test_script.name}: {e}")
        return False

def main():
    log("=" * 80)
    log("Phase 4.2 — Per-Request Lifecycle Accounting & Exactly-Once Cleanup")
    log("=" * 80)
    
    # Verify binary exists
    binary = REPO_ROOT / "artifact/build/serving_native/neurx_serve"
    if not binary.exists():
        log(f"✗ ERROR: Production binary not found: {binary}")
        return False
    
    log(f"✓ Production binary: {binary}")
    log(f"  Size: {binary.stat().st_size} bytes")
    
    # Verify model exists
    model = pathlib.Path("/app/shuwen/model/Qwen3.6-35B-A3B")
    if not model.exists():
        log(f"✗ ERROR: Model not found: {model}")
        return False
    
    log(f"✓ Model: {model}")
    
    # Verify test files exist
    test_files = [
        "02_terminal_cancel_100.py",
    ]
    
    for test_file in test_files:
        test_path = REPORT_DIR / test_file
        if not test_path.exists():
            log(f"✗ ERROR: Test file not found: {test_path}")
            return False
        log(f"✓ Test file: {test_file}")
    
    # Run tests
    log("\nStarting test execution...")
    test_results = {}
    
    # Terminal cancellation test
    if True:  # TODO: Enable when binary is ready
        test_name = "terminal_cancellation_100"
        test_file = REPORT_DIR / "02_terminal_cancel_100.py"
        log(f"\n--- Test: {test_name} ---")
        success = run_test(test_file)
        test_results[test_name] = {
            'status': 'PASS' if success else 'FAIL',
            'script': test_file.name
        }
    
    # Print summary
    log("\n" + "=" * 80)
    log("TEST SUMMARY")
    log("=" * 80)
    
    passed = sum(1 for r in test_results.values() if r['status'] == 'PASS')
    failed = sum(1 for r in test_results.values() if r['status'] == 'FAIL')
    
    for test_name, result in test_results.items():
        status_symbol = "✓" if result['status'] == 'PASS' else "✗"
        log(f"{status_symbol} {test_name}: {result['status']}")
    
    log(f"\nTotal: {passed} passed, {failed} failed")
    log("=" * 80)
    
    # Save master results
    master_results = {
        'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'phase': 'phase4.2',
        'test_results': test_results,
        'summary': {
            'total': len(test_results),
            'passed': passed,
            'failed': failed
        }
    }
    
    output_file = REPORT_DIR / "00_master_results.json"
    with open(output_file, 'w') as f:
        json.dump(master_results, f, indent=2)
    
    log(f"\nMaster results saved to: {output_file}")
    
    return failed == 0

if __name__ == '__main__':
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception as e:
        log(f"\n✗ FATAL: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(2)
