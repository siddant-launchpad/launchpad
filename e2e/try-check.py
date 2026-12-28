"""Proves that `make try` works, using it like a visitor: python3 e2e/try-check.py [address]. Needs nothing but Python."""
import json
import sys
import time
import urllib.request

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8020"


def ask(path, method="GET", body=None):
    request = urllib.request.Request(URL + path, json.dumps(body).encode() if body else None, method=method,
                                     headers={"Content-Type": "application/json", "Origin": URL})
    with urllib.request.urlopen(request, timeout=20) as answer:
        content = answer.read()
        return json.loads(content) if "json" in answer.headers["Content-Type"] else content.decode()


def follow(run):
    for _ in range(90):
        run = ask(f"/api/runs/{run['id']}")
        if run["finished_at"]:
            break
        time.sleep(1)
    print(f"{run['kind']}: {run['status']}. Steps: {', '.join(s['name'] + ' ' + s['status'] for s in run['steps'])}")
    assert run["status"] == "succeeded", run["error"]


assert '<div id="root">' in ask("/")
me = ask("/api/auth/me")
print(f"Signed in as {me['login']}. Every page says: {me['notice']}")
assert "simulated" in me["notice"]
follow(ask("/api/services", "POST", {"name": "hello", "template": "python-api", "postgres": True}))
for _ in range(20):   # the worker looks at its health every second
    service = ask("/api/services/hello")
    if service["health"] == "healthy":
        break
    time.sleep(1)
print(f"hello is {service['health']}, at {service['url']}: {ask(service['url'].removeprefix(URL))}")
assert service["health"] == "healthy"
follow(ask("/api/services/hello", "DELETE", {"confirm": "hello"}))
assert ask("/api/services") == []
print("Everything worked")
