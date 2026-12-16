#!/usr/bin/env python3
"""Request-validation probes; does not load a model or require GPU."""
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

BINARY = os.path.realpath(os.environ.get("NEURX_SERVER_BINARY", "/tmp/neurx-server-phase2-final/neurx_serve"))
PORT = int(os.environ.get("NEURX_TEST_PORT", "18980"))
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
BASE = {"model": "test-model", "messages": [{"role": "user", "content": "hi"}]}

def main():
    p = subprocess.Popen([BINARY, "--model", "/nonexistent-neurx-model", "--served-model-name", "test-model", "--port", str(PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failures = []
    try:
        time.sleep(1)
        cases = [("malformed", b"{"), ("missing messages", b"{}"), ("empty messages", b'{"messages":[]}'),
                 ("wrong model", json.dumps({**BASE, "model": "wrong"}).encode()),
                 ("invalid temperature", json.dumps({**BASE, "temperature": -1}).encode()),
                 ("unsupported top_k", json.dumps({**BASE, "top_k": 5}).encode()),
                 ("invalid max_tokens", json.dumps({**BASE, "max_tokens": -1}).encode()),
                 ("unknown parameter", json.dumps({**BASE, "unrecognized_parameter": True}).encode())]
        for name, body in cases:
            req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=10) as r: status, content = r.status, r.read()
            except urllib.error.HTTPError as e: status, content = e.code, e.read()
            obj = json.loads(content)
            print(name, status, json.dumps(obj, ensure_ascii=False), flush=True)
            if status != 400 or "error" not in obj: failures.append(name)
        print("FAILURES", failures, flush=True)
        assert not failures
    finally:
        p.terminate(); p.wait(timeout=10)

if __name__ == "__main__": main()
