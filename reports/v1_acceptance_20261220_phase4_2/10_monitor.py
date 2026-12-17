#!/usr/bin/env python3
"""
Phase 4.2 — Test Monitoring Dashboard

Monitors test execution and provides real-time progress updates.
Polls:
- Server process status
- Test script status
- Result file generation
- Test progress from logs
"""

import subprocess
import time
import sys
from pathlib import Path
from datetime import datetime

def get_server_status():
    """Check if server is running"""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "neurx_serve"],
            capture_output=True,
            text=True
        )
        pids = result.stdout.strip().split('\n')
        pids = [p for p in pids if p]
        return {
            "running": len(pids) > 0,
            "pid_count": len(pids),
            "pids": pids
        }
    except:
        return {"running": False, "pid_count": 0, "pids": []}

def get_test_status():
    """Check if test script is running"""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "02_terminal_cancel_100_v2.py"],
            capture_output=True,
            text=True
        )
        pids = result.stdout.strip().split('\n')
        pids = [p for p in pids if p]
        return {
            "running": len(pids) > 0,
            "pid_count": len(pids),
            "pids": pids
        }
    except:
        return {"running": False, "pid_count": 0, "pids": []}

def get_test_progress():
    """Get progress from test log"""
    log_file = Path(__file__).parent / "02_terminal_cancel_100_stderr.log"
    
    if not log_file.exists():
        return {"total": 0, "completed": 0}
    
    try:
        with open(log_file) as f:
            lines = f.readlines()
        
        completed = sum(1 for line in lines if line.startswith("request="))
        return {"total": 100, "completed": completed}
    except:
        return {"total": 100, "completed": 0}

def get_result_files():
    """Check which result files exist"""
    report_dir = Path(__file__).parent
    files = {
        "terminal_cancel": report_dir / "02_terminal_cancel_100_v2.json",
        "normal_completion": report_dir / "03_normal_completion.json",
        "queued_cancellation": report_dir / "04_queued_cancellation.json",
        "active_cancellation": report_dir / "05_active_cancellation.json",
        "disconnect": report_dir / "06_disconnect.json",
        "shutdown": report_dir / "07_shutdown.json",
        "negative_controls": report_dir / "08_negative_controls.json",
        "accounting": report_dir / "09_resource_accounting.json"
    }
    
    return {name: file.exists() for name, file in files.items()}

def main():
    """Main monitoring loop"""
    
    print("=" * 80)
    print("Phase 4.2 — Test Monitoring Dashboard")
    print("=" * 80)
    print()
    
    # Initial status
    start_time = time.time()
    
    while True:
        elapsed = time.time() - start_time
        
        # Clear screen and print header
        print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Elapsed: {elapsed:.0f}s")
        print("-" * 80)
        
        # Server status
        server_status = get_server_status()
        print(f"\nServer Status: {'✓ RUNNING' if server_status['running'] else '✗ STOPPED'}")
        if server_status['running']:
            print(f"  PIDs: {', '.join(server_status['pids'][:3])}")
        
        # Test status
        test_status = get_test_status()
        print(f"\nTest Status: {'✓ RUNNING' if test_status['running'] else '✗ STOPPED'}")
        if test_status['running']:
            progress = get_test_progress()
            print(f"  Progress: {progress['completed']}/100 iterations")
            if progress['completed'] > 0:
                rate = progress['completed'] / elapsed * 60  # iterations per minute
                remaining = (100 - progress['completed']) / rate if rate > 0 else float('inf')
                print(f"  Rate: {rate:.1f} iter/min")
                print(f"  ETA: +{remaining:.0f}s")
        
        # Result files
        result_files = get_result_files()
        print(f"\nResult Files:")
        for name, exists in result_files.items():
            status = "✓" if exists else "○"
            print(f"  {status} {name}")
        
        # Determine overall status
        all_done = not test_status['running'] and all(result_files.values())
        
        if all_done:
            print(f"\n{'=' * 80}")
            print("✓ All tests completed!")
            print(f"Total elapsed: {elapsed:.0f}s")
            print("=" * 80)
            break
        
        # Wait before next update
        time.sleep(5)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nMonitoring stopped by user")
        sys.exit(0)
