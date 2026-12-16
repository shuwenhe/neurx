#!/usr/bin/env python3
"""Real-model isolation, multi-turn, stream disconnect, and recovery checks."""
import json
import os
import socket
import subprocess
import time
import urllib.request

BINARY = os.path.realpath(os.environ.get("NEURX_SERVER_BINARY", "/tmp/neurx-server-phase2-final/neurx_serve"))
MODEL_DIR = os.environ.get("NEURX_MODEL_DIR", "/app/shuwen/model/Qwen3.6-35B-A3B")
MODEL = "neurx-qwen3.6-35b-a3b"
PORT = int(os.environ.get("NEURX_TEST_PORT", "18978"))
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"

def chat(messages, max_tokens=32):
    body = {"model": MODEL, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as response:
        data = json.load(response)
    result = data["choices"][0]["message"]["content"]
    print("response", json.dumps(result, ensure_ascii=False), flush=True)
    assert result
    return result

def turn(history, prompt, max_tokens=32):
    history.append({"role": "user", "content": prompt})
    reply = chat(history, max_tokens)
    history.append({"role": "assistant", "content": reply})
    return reply

def main():
    with open("/tmp/neurx-phase2-isolation-server.log", "w") as log:
        p = subprocess.Popen([BINARY, "--model", MODEL_DIR, "--served-model-name", MODEL, "--port", str(PORT)], stdout=log, stderr=subprocess.STDOUT)
        try:
            time.sleep(1)
            assert p.poll() is None and os.readlink(f"/proc/{p.pid}/exe") == BINARY
            a, b = [], []
            turn(a, "我的名字是 Alice，请记住。", 16)
            turn(b, "我的名字是 Bob，请记住。", 16)
            assert "Alice" in turn(a, "你记住我的名字是什么？只回答名字。", 16)
            assert "Bob" in turn(b, "你记住我的名字是什么？只回答名字。", 16)
            print("PASS two client isolation", flush=True)
            for i in range(10):
                assert str(i) in turn(a, f"Reply only with the number {i}.", 8)
                print("multiturn", i + 1, flush=True)
            print("PASS ten client-managed turns", flush=True)
            a.clear()  # Stateless OpenAI requests: reset is clearing client history.
            turn(a, "My name is Carol. Remember it.", 12)
            assert "Carol" in turn(a, "What is my name? Reply with the name only.", 12)
            print("PASS client history reset and new conversation", flush=True)
            body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": "Count from 1 to 100."}], "max_tokens": 100, "stream": True}).encode()
            sock = socket.create_connection(("127.0.0.1", PORT), timeout=10)
            sock.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
            sock.settimeout(600)
            received = sock.recv(4096)
            assert b"200 OK" in received
            sock.close()
            print("client closed after headers", flush=True)
            assert chat([{"role": "user", "content": "What is 2 + 2?"}], 12)
            print("PASS request after disconnected stream", flush=True)
        finally:
            p.terminate()
            try: p.wait(timeout=30)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
            print("server_exit", p.returncode, flush=True)

if __name__ == "__main__": main()
