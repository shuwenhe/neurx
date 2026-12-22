#!/usr/bin/env python3
"""Real-model FIFO smoke test, with warmup excluded from request timings."""
import concurrent.futures
import json
import os
import subprocess
import threading
import time
import urllib.request

BINARY = os.path.realpath(os.environ.get("NEURX_SERVER_BINARY", "/tmp/neurx-server-phase2-build/neurx_serve"))
MODEL_DIR = os.environ.get("NEURX_MODEL_DIR", "/app/shuwen/model/Qwen3.6-35B-A3B")
MODEL = "neurx-qwen3.6-35b-a3b"
PORT = int(os.environ.get("NEURX_TEST_PORT", "18977"))
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"

def request(label, max_tokens):
    body = {"model": MODEL, "messages": [{"role": "user", "content": f"What is {label} + 2? Answer briefly."}], "max_tokens": max_tokens, "temperature": 0, "stream": True}
    request = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": "Bearer phase512-local-key"})
    start = time.monotonic(); first = None; text = ""; ident = None; done = False
    with urllib.request.urlopen(request, timeout=600) as response:
        for raw in response:
            line = raw.decode().strip()
            if line == "data: [DONE]": done = True; break
            if line.startswith("data: "):
                chunk = json.loads(line[6:]); ident = chunk["id"]
                piece = chunk["choices"][0]["delta"].get("content")
                if piece:
                    if first is None: first = time.monotonic()
                    text += piece
    end = time.monotonic()
    result = {"label": label, "id": ident, "start": start, "first": first, "finish": end, "total_s": round(end-start, 3), "text": text, "done": done}
    print(json.dumps(result, ensure_ascii=False), flush=True)
    assert done and first is not None and text
    return result

def main():
    log_path = os.environ.get("NEURX_TEST_SERVER_LOG", "/tmp/neurx-phase2-concurrency-server.log")
    with open(log_path, "w") as log:
        p = subprocess.Popen([BINARY, "--model", MODEL_DIR, "--served-model-name", MODEL, "--port", str(PORT)], stdout=log, stderr=subprocess.STDOUT)
        try:
            time.sleep(1)
            assert p.poll() is None and os.readlink(f"/proc/{p.pid}/exe") == BINARY
            print("pid", p.pid, "exe", BINARY, flush=True)
            request(0, 1)
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                futures = []
                for label in (1, 2, 3):
                    futures.append(pool.submit(request, label, 8)); time.sleep(0.3)
                results = [f.result() for f in futures]
            assert len({r["id"] for r in results}) == 3
            assert results[0]["first"] <= results[1]["first"] <= results[2]["first"]
            print("PASS three real requests completed in admission order", flush=True)
        finally:
            p.terminate()
            try: p.wait(timeout=20)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
            print("server_exit", p.returncode, flush=True)

if __name__ == "__main__": main()
