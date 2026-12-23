"""Live proof, not part of `make test`: follow a real create or delete, and with --kill, SIGKILL the worker in every step.

    python backend/tests/live_kill.py create kill-test '{"template": "python-api", "postgres": true}' --kill
    python backend/tests/live_kill.py delete kill-test --kill
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HEADER = (Path.home() / ".config/launchpad/api-header").read_text().strip().split(": ", 1)
NODE = "self-heal-control-plane"


def call(method, path, body=None):
    request = urllib.request.Request("http://launchpad.localhost/api" + path, method=method,
                                     data=json.dumps(body).encode() if body else None,
                                     headers={HEADER[0]: HEADER[1], "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.load(answer)


def kill_worker():
    """SIGKILL, so it gets no chance to clean up. Then drop the pod, or Kubernetes would restart it more and more slowly."""
    dead = subprocess.run(["docker", "exec", NODE, "pkill", "-9", "-f", "python -m worker.main"]).returncode == 0
    subprocess.run(["kubectl", "--context", "kind-self-heal", "-n", "launchpad", "delete", "pod", "-l", "app=worker",
                    "--grace-period=0", "--force", "--wait=false"], capture_output=True)
    return dead


action, name, *rest = sys.argv[1:]
kill = "--kill" in rest
start = time.monotonic()
if action == "create":
    run = call("POST", "/services", {"name": name} | json.loads(rest[0]))
else:
    run = call("DELETE", f"/services/{name}", {"confirm": name})
print(f"{time.strftime('%FT%T%z')} {action} {name}, run {run['id']}, kill={kill}", flush=True)
killed, last = set(), None
while not run["finished_at"]:
    step = next((step for step in run["steps"] if step["status"] == "running"), None)
    if step and (step["name"], step["message"]) != last:
        last = step["name"], step["message"]
        print(f"{time.monotonic() - start:6.1f}s {step['name']}: {step['message'] or 'started'}", flush=True)
    if kill and step and step["name"] not in killed:
        killed.add(step["name"])
        print(f"{time.monotonic() - start:6.1f}s {step['name']}: worker killed: {kill_worker()}", flush=True)
    time.sleep(0.05)
    try:
        run = call("GET", f"/runs/{run['id']}")
    except OSError:
        time.sleep(1)
print(f"{time.monotonic() - start:6.1f}s {run['status']}  error={run['error']}  leftovers={run['leftovers']}")
for step in run["steps"]:
    print(f"  {step['name']:14}{step['status']:9}attempts={step['attempts']:<4}{json.dumps(step['result'])}")
