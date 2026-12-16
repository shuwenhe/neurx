#!/usr/bin/env python3
"""Real-model binary validation; requires the official OpenAI Python SDK."""
import hashlib
import json
import os
import subprocess
import time
import urllib.request
from openai import OpenAI

BINARY = os.path.realpath(os.environ.get("NEURX_SERVER_BINARY", "/tmp/neurx-server-v1-build/neurx_serve"))
MODEL_DIR = os.environ.get("NEURX_MODEL_DIR", "/app/shuwen/model/Qwen3.6-35B-A3B")
MODEL = "neurx-qwen3.6-35b-a3b"
PORT = int(os.environ.get("NEURX_TEST_PORT", "18976"))
BASE = f"http://127.0.0.1:{PORT}"
BODY = {"model": MODEL, "messages": [{"role": "user", "content": "What is 2 + 2?"}], "max_tokens": 16, "temperature": 0}

def main():
    with open(BINARY, "rb") as f:
        print("binary", BINARY, "sha256", hashlib.file_digest(f, "sha256").hexdigest(), flush=True)
    p = subprocess.Popen([BINARY, "--model", MODEL_DIR, "--served-model-name", MODEL, "--port", str(PORT)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(1)
        assert p.poll() is None, "server did not start"
        exe = os.readlink(f"/proc/{p.pid}/exe")
        print("pid", p.pid, "exe", exe, flush=True)
        assert exe == BINARY
        with urllib.request.urlopen(BASE + "/v1/models", timeout=10) as r:
            data = json.load(r)
            assert r.status == 200 and any(m["id"] == MODEL for m in data["data"])
            print("models", r.status, json.dumps(data), flush=True)
        req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(BODY).encode(), headers={"Content-Type": "application/json"})
        t = time.monotonic()
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.load(r)
            print("http", r.status, "seconds", round(time.monotonic()-t, 3), json.dumps(data, ensure_ascii=False), flush=True)
            assert r.status == 200 and data["choices"][0]["message"]["content"]
        req = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps({**BODY, "stream": True}).encode(), headers={"Content-Type": "application/json"})
        t = time.monotonic(); chunks = []; done = False
        with urllib.request.urlopen(req, timeout=600) as r:
            assert r.headers.get_content_type() == "text/event-stream"
            for line in r:
                line = line.decode().strip()
                if line == "data: [DONE]": done = True; break
                if line.startswith("data: "):
                    item = json.loads(line[6:]); chunks.append((round(time.monotonic()-t, 3), item))
        print("raw_sse", json.dumps(chunks, ensure_ascii=False), "done", done, flush=True)
        assert done and any(c[1]["choices"][0]["delta"].get("content") for c in chunks)
        assert chunks[-1][1]["choices"][0]["finish_reason"] in ("stop", "length")
        c = OpenAI(base_url=BASE + "/v1", api_key="neurx-local", timeout=600, max_retries=0)
        t = time.monotonic(); result = c.chat.completions.create(**BODY)
        print("sdk", round(time.monotonic()-t, 3), repr(result.choices[0].message.content), flush=True)
        assert result.choices[0].message.content
        t = time.monotonic(); values = []
        for chunk in c.chat.completions.create(**BODY, stream=True):
            values.append((round(time.monotonic()-t, 3), chunk.choices[0].delta.content, chunk.choices[0].finish_reason))
        print("sdk_sse", values, flush=True)
        assert any(v[1] for v in values) and values[-1][2] in ("stop", "length")
        print("PASS binary validation", flush=True)
    finally:
        p.terminate()
        try: output = p.communicate(timeout=10)[0]
        except subprocess.TimeoutExpired: p.kill(); output = p.communicate()[0]
        print("server_exit", p.returncode, "server_log", output, flush=True)

if __name__ == "__main__": main()
