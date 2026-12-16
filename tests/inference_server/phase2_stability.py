#!/usr/bin/env python3
"""Long real-model stability run; defaults exercise the requested full gates."""
import concurrent.futures
import json
import os
import statistics
import subprocess
import time
import urllib.request

BINARY = os.path.realpath(os.environ.get("NEURX_SERVER_BINARY", "/tmp/neurx-server-phase2-final/neurx_serve"))
MODEL_DIR = os.environ.get("NEURX_MODEL_DIR", "/app/shuwen/model/Qwen3.6-35B-A3B")
PORT = int(os.environ.get("NEURX_TEST_PORT", "18979"))
MODEL = "neurx-qwen3.6-35b-a3b"
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
SECONDS = int(os.environ.get("NEURX_SOAK_SECONDS", "1800"))
COUNT = int(os.environ.get("NEURX_SEQUENTIAL_COUNT", "100"))

def request(i):
    prompt = "Reply with the single digit " + ("4." if i % 2 == 0 else "9.")
    body = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 1}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=900) as response:
        assert response.status == 200
        result = json.load(response)
    text = result["choices"][0]["message"]["content"]
    assert text, "empty completion"
    return {"case": i % 2, "text": text, "seconds": time.monotonic()-started, "id": result["id"]}

def sample(pid):
    try:
        gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"], text=True).strip()
        with open(f"/proc/{pid}/status") as f:
            rss = next((line.strip() for line in f if line.startswith("VmRSS:")), "unknown")
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/metrics", timeout=5) as response:
            metrics = response.read().decode().strip().replace("\n", "; ")
        print("sample", time.monotonic(), "gpu_mib_util", gpu, rss, metrics, flush=True)
    except Exception as exc:
        print("sample_error", repr(exc), flush=True)

def main():
    with open("/tmp/neurx-phase2-stability-server.log", "w") as log:
        p = subprocess.Popen([BINARY, "--model", MODEL_DIR, "--served-model-name", MODEL, "--port", str(PORT)], stdout=log, stderr=subprocess.STDOUT)
        try:
            time.sleep(1)
            assert p.poll() is None and os.readlink(f"/proc/{p.pid}/exe") == BINARY
            print("pid", p.pid, "exe", BINARY, flush=True)
            baselines = [request(0), request(1)]
            print("warmup", baselines, flush=True)
            expected = [x["text"] for x in baselines]
            assert expected[0] != expected[1], "sentinels must generate distinct tokens"
            durations = []
            def check(result):
                assert result["text"] == expected[result["case"]], result
                durations.append(result["seconds"])
            started = time.monotonic(); count = 0
            while count < COUNT or time.monotonic() - started < SECONDS:
                result = request(count); check(result); count += 1
                print("sequential_soak", count, "elapsed", round(time.monotonic()-started, 1), json.dumps(result), flush=True)
                if count % 5 == 0: sample(p.pid)
            print("PASS sequential", count, "soak_seconds", round(time.monotonic()-started, 1), flush=True)
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                results = list(pool.map(request, range(10)))
            for result in results: check(result)
            assert len({r["id"] for r in results}) == 10
            print("PASS concurrent 10", json.dumps(results), flush=True)
            durations.sort()
            p95 = durations[min(len(durations)-1, int(0.95 * len(durations)))]
            print("latencies seconds p50", statistics.median(durations), "p95", p95, flush=True)
            sample(p.pid)
        finally:
            p.terminate()
            try: p.wait(timeout=30)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
            print("server_exit", p.returncode, flush=True)

if __name__ == "__main__": main()
