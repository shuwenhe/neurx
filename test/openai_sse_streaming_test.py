"""Protocol-only OpenAI gateway smoke test. It does not exercise CUDA inference."""
import subprocess
import sys
import time
import urllib.request
import json


def get(url):
    with urllib.request.urlopen(url, timeout=2) as response:
        return response.status, response.read().decode("utf-8")

def post(url, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type":"application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=2) as response:
        return response.status, response.headers.get("Content-Type"), response.read().decode("utf-8")


def main():
    fake = subprocess.Popen([sys.argv[2], "18081"])
    real = None
    try:
        time.sleep(0.2)
        status, health = get("http://127.0.0.1:18081/health")
        assert status == 200
        assert json.loads(health)["status"] == "healthy"
        status, models = get("http://127.0.0.1:18081/v1/models")
        assert status == 200
        assert json.loads(models)["object"] == "list"
        status, content_type, stream = post(
            "http://127.0.0.1:18081/v1/chat/completions",
            {"model":"fake","messages":[{"role":"user","content":"test"}],"stream":True},
        )
        assert status == 200
        assert content_type.startswith("text/event-stream")
        assert "chat.completion.chunk" in stream
        assert "data: [DONE]" in stream
        print("PASS: HTTP health, models, and SSE protocol fake backend")
    finally:
        fake.terminate()
        fake.wait(timeout=5)


if __name__ == "__main__":
    main()
