#!/usr/bin/env python3
"""Time launches on the real system, one after the other: infra/time-launches.py bench 10 > docs/evidence/...

Sends the request the website's form sends, waits for the end, then deletes the service (its repo stays, archived).
Prints one JSON line per launch. The time is Launchpad's own: from the request to the last step's end.
"""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HEADER = f"@{Path.home()}/.config/launchpad/api-header"


def api(path, method="GET", body=None):
    done = subprocess.run(["curl", "-sS", "-m", "20", "--retry", "5", "-X", method, "-H", HEADER, "-H",
                           "content-type: application/json", *(["-d", json.dumps(body)] if body else []),
                           f"http://launchpad.localhost/api{path}"], check=True, capture_output=True, text=True)
    return json.loads(done.stdout)


def finished(run):
    while not run["finished_at"]:
        time.sleep(5)
        run = api(f"/runs/{run['id']}")
    return run


def seconds(start, end):
    return round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds(), 1)


prefix, count = sys.argv[1], int(sys.argv[2])
for n in range(1, count + 1):
    name = f"{prefix}-{n}"
    run = api("/services", "POST", {"name": name, "template": "python-api"})
    if "id" not in run:
        sys.exit(f"{name} was refused: {run}")
    run = finished(run)
    print(json.dumps({"service": name, "run": run["id"], "status": run["status"], "error": run["error"],
                      "seconds": seconds(run["created_at"], run["finished_at"]),
                      "steps": {s["name"]: seconds(s["started_at"], s["finished_at"]) for s in run["steps"]
                                if s["started_at"] and s["finished_at"]}}), flush=True)
    if run["status"] == "succeeded":
        gone = finished(api(f"/services/{name}", "DELETE", {"confirm": name}))
        if gone["status"] != "succeeded":
            sys.exit(f"Could not delete {name}: {gone['error']}")
