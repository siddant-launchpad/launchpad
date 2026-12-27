#!/usr/bin/env python3
"""Record the running website's data for the public demo: infra/record-demo.py <run id of a launch>

Everything in web/src/demo-data.json comes from the real API at one moment. It becomes public, so this script takes out what
only makes sense on this laptop, and stops if something looks like a secret.
"""
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HEADER = f"@{Path.home()}/.config/launchpad/api-header"
OUT = Path(__file__).resolve().parents[1] / "web/src/demo-data.json"
SECRET = re.compile(r"gh[pousr]_\w{20}|-----BEGIN|eyJ[\w-]{20}|(password|token|secret)[\"']?\s*[:=]\s*[\"']?[\w-]{12}", re.IGNORECASE)


def ask(path):
    done = subprocess.run(["curl", "-sS", "-f", "-m", "30", "-H", HEADER, f"http://launchpad.localhost/api{path}"],
                          check=True, capture_output=True, text=True)
    try:
        return json.loads(done.stdout)
    except ValueError:
        return done.stdout   # a build log


def public(value):
    """No addresses of this laptop as links, and no numbers of pods and accounts."""
    if isinstance(value, dict):
        return {k: None if k == "url" else public(v) for k, v in value.items()}
    if isinstance(value, list):
        return [public(v) for v in value]
    return value


services = ask("/services")
# One place more than there are services, or nobody could play the launch
answers = {"/auth/me": {"login": "visitor", "role": "admin", "max_services": len(services) + 1, "org": "siddant-launchpad",
                        "service_url": "http://{}.localhost"}, "/services": services}
for path in ("/activity", "/incidents", "/apps", "/previews"):
    answers[path] = ask(path)
runs = {}
for v in services:
    base = f"/services/{v['name']}"
    answers[base] = v
    answers[f"{base}/deletion"] = ask(f"{base}/deletion")
    answers[f"{base}/runs"] = ask(f"{base}/runs")[:12]
    answers[f"/incidents?service={v['name']}"] = ask(f"/incidents?service={v['name']}")
    runs |= {run["id"]: run for run in answers[f"{base}/runs"]}
    for hours in (1, 6, 24):
        answers[f"{base}/metrics?hours={hours}"] = ask(f"{base}/metrics?hours={hours}")
        for problems in ("false", "true"):
            answers[f"{base}/logs?hours={hours}&problems={problems}"] = ask(f"{base}/logs?hours={hours}&problems={problems}")[:60]
    versions = {run["data"].get("digest"): run for run in answers[f"{base}/runs"] if run["status"] == "succeeded"}
    for digest, run in versions.items():
        if digest and digest != v["digest"]:
            answers[f"{base}/rollback/{run['id']}"] = ask(f"{base}/rollback/{run['id']}")
launch = ask(f"/runs/{sys.argv[1]}")
assert launch["kind"] == "create" and launch["status"] == "succeeded", "this run is not a launch that worked"
for run in [*runs.values(), launch]:
    answers[f"/runs/{run['id']}"] = run
    if run["kind"] in ("create", "release"):
        for job in ("test", "image"):
            try:
                log = ask(f"/runs/{run['id']}/log/{job}")[-6000:]
            except subprocess.CalledProcessError:   # this one has no log
                continue
            answers[f"/runs/{run['id']}/log/{job}"] = log
            if run is launch:
                answers[f"/runs/replay/log/{job}"] = log

text = json.dumps({"recorded_at": datetime.now(UTC).isoformat(), "answers": public(answers), "launch": public(launch)}, indent=1)
if found := SECRET.search(text):
    sys.exit(f"Not written: this looks like a secret, near {text[max(0, found.start() - 60):found.start()]!r}")
OUT.write_text(text + "\n")
print(f"{OUT.name}: {len(answers)} answers, {len(text) // 1024} KiB")
