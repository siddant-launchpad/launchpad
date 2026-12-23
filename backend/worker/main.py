"""The worker process: runs the saved workflows, and turns new builds into releases."""
import logging
import signal
import time
from pathlib import Path

import yaml

from core import config
from core.db import Service, Session
from worker import engine
from worker.steps import folder, gh

log = logging.getLogger("worker")
ALIVE = Path("/tmp/worker-alive")   # the liveness probe checks its age
RELEASE_CHECK_SECONDS = 30


def find_releases():
    """A new successful build on main becomes a release. Each build gets one try."""
    with Session() as s:
        live = engine.services(s, "live")
    for found in live:
        try:   # trouble with one repo must not hold up the others
            find_release(found.id)
        except Exception as exc:
            log.warning("%s: can't check for new builds: %s", found.name, exc)


def find_release(service_id):
    with Session.begin() as s:
        v = s.get(Service, service_id, with_for_update=True)   # a delete request can't slip in between
        if v.status != "live" or engine.active_run(s, v):
            return
        builds = gh.builds(v.name, "branch=main&status=success&per_page=1")
        if builds and builds[0]["id"] > (v.build_id or 0) and builds[0]["head_sha"] != v.commit:
            v.build_id = builds[0]["id"]
            engine.start(s, v, "release", "launchpad", {"commit": builds[0]["head_sha"], "build_id": v.build_id})


def adopt():
    """Add services that are in the GitOps repo but not in the database: made by hand, or the database was lost."""
    listing = gh.get(f"/repos/{config.ORG}/{config.GITOPS_REPO}/contents/services") or []
    with Session.begin() as s:
        known = {v.name for v in engine.services(s, "creating", "live", "deleting", "stuck")}
        for name in {entry["name"] for entry in listing if entry["type"] == "dir"} - known:
            values = yaml.safe_load(gh.read(config.GITOPS_REPO, folder(name, "values.yaml"), "main"))
            repo = gh.repo(name)
            builds = gh.builds(name, "branch=main&status=success&per_page=1")
            s.add(Service(name=name, template=f"python-{values['kind']}", owner="admin", status="live",
                          postgres=values.get("postgres", {}).get("enabled", False),
                          valkey=values.get("valkey", {}).get("enabled", False), digest=values["image"]["digest"],
                          repo_id=repo and repo["id"], build_id=builds[0]["id"] if builds else None))
            log.info("adopted %s from the GitOps repo", name)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))   # finish the current attempt, then stop
    adopted, next_check = False, 0.0
    while not stopping:
        ALIVE.touch()
        busy = False
        try:
            busy = engine.tick()
            if time.monotonic() > next_check:
                next_check = time.monotonic() + RELEASE_CHECK_SECONDS
                if not adopted:
                    adopt()
                    adopted = True
                find_releases()
        except Exception as exc:   # the database or GitHub is away: keep the worker alive and try again
            log.warning("%s: %s", type(exc).__name__, str(exc).splitlines()[0] if str(exc) else "")
            time.sleep(5)
        if not busy:
            time.sleep(1)


if __name__ == "__main__":
    main()
