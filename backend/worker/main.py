"""The worker process: runs the saved workflows, and turns new builds into releases."""
import base64
import logging
import random
import re
import signal
import time
from datetime import timedelta
from pathlib import Path

import yaml
from sqlalchemy import delete, func, null, select, update
from sqlalchemy.dialects.postgresql import insert

from core import config, healer, outside, watching
from core.db import App, Service, Session
from core.errors import Permanent
from worker import engine, previews
from worker.steps import depends_on, folder, gh, level_of, test_safe

log = logging.getLogger("worker")
ALIVE = Path("/tmp/worker-alive")   # the liveness probe checks its age
RELEASE_CHECK_SECONDS = 30
HEALTH_CHECK_SECONDS = 10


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
        newest = gh.builds(v.name, "branch=main&per_page=1")
        if not newest or newest[0]["status"] == "completed":   # until a running build ends, the last answer stays
            # A build of what is live already, run once more, leaves nothing out
            bad = newest and newest[0]["conclusion"] != "success" and newest[0]["head_sha"] != v.commit
            v.failed_build = {"commit": newest[0]["head_sha"], "url": newest[0]["html_url"],
                              "ended_with": newest[0]["conclusion"]} if bad else None
        builds = gh.builds(v.name, "branch=main&status=success&per_page=1")
        if builds and builds[0]["id"] > (v.build_id or 0) and builds[0]["head_sha"] != v.commit:
            v.build_id = builds[0]["id"]
            engine.start(s, v, "release", "launchpad", {"commit": builds[0]["head_sha"], "build_id": v.build_id})


def watch_health():
    """Copy what the cluster says about each service into the database, for the website."""
    with Session() as s:
        running = engine.services(s, "creating", "live", "deleting", "stuck")
    try:
        firing, measured = watching.alerts(), watching.measured()
    except Exception as exc:   # not knowing is not the same as no alerts
        log.warning("can't read the alerts: %s", exc)
        firing = measured = None
    for v in running:
        try:
            rollout = outside.cluster(f"/apis/argoproj.io/v1alpha1/namespaces/svc-{v.name}/rollouts/{v.name}")
        except Exception as exc:   # the old answer stays, and gets old: the API says so
            log.warning("%s: can't read its health: %s", v.name, exc)
            continue
        status = (rollout or {}).get("status", {})
        security = settings(rollout["spec"]["template"]["spec"]) if rollout else {}
        protection = healer.protection(healer.target(v.name), level_of(rollout) if rollout else None) | {
            "test_safe": bool(rollout) and test_safe(rollout),
            "measured": None if measured is None else (f"svc-{v.name}", v.name) in measured}
        with Session.begin() as s:
            s.execute(update(Service).where(Service.id == v.id).values(
                phase=status.get("phase", "Missing"), phase_message=status.get("message"), phase_at=func.now(),
                security=Service.security.concat(security), protection=protection,
                depends_on=depends_on(rollout) if rollout else [],
                alerts=null() if firing is None else firing.get(f"svc-{v.name}", [])))


def watch_apps():
    """Find what else runs in the cluster, and whether it is ready for a healer."""
    measured, files = watching.measured(), enrolments()
    for kind, path in (("Rollout", "/apis/argoproj.io/v1alpha1/rollouts"), ("Deployment", "/apis/apps/v1/deployments")):
        for item in outside.cluster(path)["items"]:
            namespace, name = item["metadata"]["namespace"], item["metadata"]["name"]
            # svc- is a service, pre-<service>-<number> the preview of a pull request
            if namespace in config.PLATFORM or namespace.startswith("svc-") or re.fullmatch(r"pre-.+-\d+", namespace):
                continue
            # A Rollout with a workloadRef has no pod template of its own: not checked, instead of a wrong answer
            spec = (item["spec"].get("template") or {}).get("spec")
            pod = settings(spec) if spec else {}
            numbers = measured.get((namespace, name))
            checks = {"rollout": kind == "Rollout", "probes": pod.get("probes"), "limits": pod.get("limits"),
                      "metrics": numbers is not None, "tests": False, "worker": numbers == "worker"}
            level = files.get((namespace, name), {}).get("level")
            values = dict(kind=kind, checks=checks, seen_at=func.now(),
                          protection=healer.protection(f"{namespace}/{name}", level))
            with Session.begin() as s:
                s.execute(insert(App).values(namespace=namespace, name=name, **values)
                          .on_conflict_do_update(index_elements=["namespace", "name"], set_=values))
    with Session.begin() as s:
        s.execute(delete(App).where(App.seen_at < func.now() - timedelta(minutes=10)))


def enrolments():
    """{(namespace, name): the enrolment} from the GitOps repo."""
    base = f"/repos/{config.ORG}/{config.GITOPS_REPO}/contents"
    listing = gh.poll(f"{base}/enrolments?ref={config.GITOPS_BRANCH}") or []
    files = [yaml.safe_load(base64.b64decode(gh.poll(f"{base}/{entry['path']}?ref={config.GITOPS_BRANCH}")["content"]))
             for entry in listing]
    return {(f["namespace"], f["name"]): f for f in files}


def enrol():
    """Write the levels that somebody chose for other apps into the GitOps repo. Safe to repeat: it writes the wish itself."""
    with Session() as s:
        waiting = s.scalars(select(App).where(App.wanted.is_not(None))).all()
    for app in waiting:
        path, head = f"enrolments/{app.namespace}.{app.name}.yaml", gh.head(config.GITOPS_REPO)
        old = gh.read(config.GITOPS_REPO, path, head)
        new = None
        if app.wanted != "off":
            # What somebody wrote there by hand, such as dependsOn, stays
            new = yaml.safe_dump({"kind": "worker" if app.checks["worker"] else "api"} | yaml.safe_load(old or "{}") | {
                "namespace": app.namespace, "name": app.name, "level": app.wanted, "chart": config.CHART_COMMIT}, sort_keys=False)
        if new != old:
            gh.commit(config.GITOPS_REPO, head, {path: new}, f"{app.namespace}/{app.name}: healing {app.wanted}")
        with Session.begin() as s:   # a newer wish, made meanwhile, stays
            s.execute(update(App).where(App.namespace == app.namespace, App.name == app.name, App.wanted == app.wanted)
                      .values(wanted=None))


def settings(pod):
    """The part of the scorecard that is set in the cluster, for the service's own container."""
    container = pod["containers"][0]
    own = pod.get("securityContext", {}) | container.get("securityContext", {})
    return {"limits": {"cpu", "memory"} <= container.get("resources", {}).get("limits", {}).keys(),
            "probes": "livenessProbe" in container and "readinessProbe" in container,
            "locked": own.get("runAsNonRoot") is True and own.get("allowPrivilegeEscalation") is False
                      and own.get("readOnlyRootFilesystem") is True}


def watch_supply_chain():
    """The part that comes with the image, once per version. It is slow, so one service at a time, and a random one:
    trouble with one image must not hold up the others."""
    with Session() as s:
        new = [v for v in engine.services(s, "live") if v.digest and v.security.get("digest") != v.digest]
    if not new:
        return
    v = random.choice(new)
    try:
        outside.verify_signature(v.name, v.digest, v.commit)
        signed = True
    except Permanent as exc:
        log.warning("%s: %s", v.name, exc)
        signed = False
    found = {"digest": v.digest, "signed": signed, "packages": outside.sbom_packages(v.name, v.digest)}
    with Session.begin() as s:
        s.execute(update(Service).where(Service.id == v.id).values(security=Service.security.concat(found)))


def adopt():
    """Add services that are in the GitOps repo but not in the database: made by hand, or the database was lost."""
    listing = gh.get(f"/repos/{config.ORG}/{config.GITOPS_REPO}/contents/services?ref={config.GITOPS_BRANCH}") or []
    with Session.begin() as s:
        known = {v.name for v in engine.services(s, "creating", "live", "deleting", "stuck")}
        for name in {entry["name"] for entry in listing if entry["type"] == "dir"} - known:
            values = yaml.safe_load(gh.read(config.GITOPS_REPO, folder(name, "values.yaml"), config.GITOPS_BRANCH))
            repo = gh.repo(name)
            builds = gh.builds(name, "branch=main&status=success&per_page=1")
            s.add(Service(name=name, template=f"python-{values['kind']}", owner="admin", status="live",
                          postgres=values.get("postgres", {}).get("enabled", False),
                          valkey=values.get("valkey", {}).get("enabled", False), digest=values["image"]["digest"],
                          repo_id=repo and repo["id"], build_id=builds[0]["id"] if builds else None))
            log.info("adopted %s from the GitOps repo", name)


def in_short(exc):
    return f"{type(exc).__name__}: {str(exc).partition('\n')[0]}"


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))   # finish the current attempt, then stop
    adopted, next_check, next_health = False, 0.0, 0.0
    while not stopping:
        ALIVE.touch()
        busy = False
        try:
            busy = engine.tick()
            if time.monotonic() > next_health:
                next_health = time.monotonic() + HEALTH_CHECK_SECONDS
                watch_health()
            if time.monotonic() > next_check:
                next_check = time.monotonic() + RELEASE_CHECK_SECONDS
                if not adopted:
                    adopt()
                    adopted = True
                for job in (find_releases, watch_supply_chain, enrol, watch_apps, previews.watch_previews):
                    ALIVE.touch()   # many slow answers in one round are not a hung worker
                    try:   # trouble with one job must not hold up the others
                        job()
                    except Exception as exc:
                        log.warning("%s: %s", job.__name__, in_short(exc))
        except Exception as exc:   # the database or GitHub is away: keep the worker alive and try again
            log.warning(in_short(exc))
            time.sleep(5)
        if not busy:
            time.sleep(1)


if __name__ == "__main__":
    main()
