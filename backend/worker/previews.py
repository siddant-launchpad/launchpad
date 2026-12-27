"""Previews: a temporary copy of each open pull request.

There is no saved workflow here. Every round compares what should be there with what is there and does the next bit, so it
doesn't matter where the last round stopped. Git is again the only way into the cluster: one folder per preview.
"""
import logging
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

from sqlalchemy import select

from core import config, outside
from core.db import Preview, Service, Session
from core.errors import Permanent
from worker.steps import KINDS, gh

log = logging.getLogger("worker")


def place(name, number):
    return f"pre-{name}-{number}"


def folder(name, number):
    return f"previews/{name}-pr-{number}"


def watch_previews():
    with Session() as s:
        services = s.scalars(select(Service).where(Service.status.in_(("live", "deleting", "gone"))).order_by(Service.id)).all()
        known = {p.service_id for p in s.scalars(select(Preview))}
    for v in services:
        if v.status != "live" and v.id not in known:
            continue
        try:   # trouble with one service must not hold up the others
            look_at(v)
        except Exception as exc:
            log.warning("%s: can't look after its previews: %s", v.name, exc)
    sweep()


def sweep():
    """Take away folders that no preview knows. They appear if Launchpad stops right after a commit."""
    base = f"/repos/{config.ORG}/{config.GITOPS_REPO}/contents"
    found = {entry["name"] for entry in gh.poll(f"{base}/previews?ref={config.GITOPS_BRANCH}") or [] if entry["type"] == "dir"}
    with Session() as s:
        known = {f"{p.service.name}-pr-{p.number}" for p in s.scalars(select(Preview).where(Preview.digest.is_not(None)))}
    for name in found - known:
        log.info("removing the leftover preview %s", name)
        remove_folder(f"previews/{name}", f"{name}: leftover preview removed")


def look_at(v):
    pulls = {}
    if v.status == "live":
        for p in gh.poll(f"/repos/{config.ORG}/{v.name}/pulls?state=open&per_page=50") or []:
            # From a fork, anybody could run code here. GitHub gives such a pull request no right to publish an image either
            if (p["head"]["repo"] or {}).get("full_name") == f"{config.ORG}/{v.name}":
                pulls[p["number"]] = p
    with Session.begin() as s:
        rows = {row.number: row for row in s.scalars(select(Preview).where(Preview.service_id == v.id).with_for_update())}
        for number, p in pulls.items():
            head = p["head"]["sha"]
            if number not in rows:
                rows[number] = Preview(service_id=v.id, number=number, state="waiting", commit=head)
                s.add(rows[number])
            row = rows[number]
            row.title, row.author, row.commit = p["title"][:200], p["user"]["login"], head
        s.flush()
        for number, row in rows.items():
            if number not in pulls:                              # closed or merged, or the service is being deleted
                remove(v, row)
                s.delete(row)
            else:
                follow(s, v, row)


def follow(s, v, row):
    """The next bit of work for one open pull request."""
    now = datetime.now(UTC)
    if row.digest and now - row.created_at > timedelta(hours=config.PREVIEW_HOURS):
        row.ended = row.commit
        row.message = f"It ended after {config.PREVIEW_HOURS} hours. A new commit starts it again."
    if row.ended == row.commit:
        remove(v, row)
        row.state = "ended"
        return
    if row.ended:                                                # a new commit after the end: a fresh copy
        row.ended, row.created_at, row.ready_at = None, now, None
    digest = outside.image_digest(v.name, f"pr-{row.number}-{row.commit}")
    builds = gh.builds(v.name, f"head_sha={row.commit}", "pull_request") if digest is None or digest != row.digest else []
    # The image is there a little before its signature, so while the build runs there is nothing to judge
    if digest is None or (builds and builds[0]["status"] != "completed"):
        bad = builds and builds[0]["status"] == "completed" and builds[0]["conclusion"] != "success"
        row.state = "failed" if bad else "building"
        row.message = f"The build ended with '{builds[0]['conclusion']}': {builds[0]['html_url']}" if bad else None
        if row.digest:
            row.message = f"{row.message or 'The newest commit is being built.'} Until then, the copy of an earlier commit runs."
        return
    if digest != row.digest:
        # Counted in the database, by one worker: two copies can't slip past the limit
        others = s.scalars(select(Preview).where(Preview.digest.is_not(None))).all()
        if row.digest is None and len(others) >= config.MAX_PREVIEWS:
            row.state = "waiting"
            row.message = f"All {config.MAX_PREVIEWS} places for previews are taken. It starts when one is free."
            return
        try:
            outside.verify_signature(v.name, digest, None, ref=f"refs/pull/{row.number}/merge")
        except Permanent as exc:
            row.state, row.message = "failed", str(exc)
            return
        deploy(v, row, digest)
        if row.digest is None:
            row.created_at = now
        row.digest, row.state, row.ready_at = digest, "starting", None
    row.state, row.message = state(v, row)
    if row.state == "ready" and row.ready_at is None:
        row.ready_at = now


def deploy(v, row, digest):
    head = gh.head(config.GITOPS_REPO)
    path = folder(v.name, row.number)
    values = f"""\
# Preview of pull request {row.number} of {v.name}. Launchpad removes this folder when the pull request is closed
name: {v.name}
kind: {KINDS[v.template]}
preview: {row.number}
chart: {config.CHART_COMMIT}
image: {{ repository: ghcr.io/{config.ORG}/{v.name}, digest: "{digest}" }}
postgres: {{ enabled: {str(v.postgres).lower()} }}
valkey: {{ enabled: {str(v.valkey).lower()} }}
"""
    old = gh.read(config.GITOPS_REPO, f"{path}/values.yaml", head)
    if old == values:
        return
    files = {f"{path}/values.yaml": values}
    if old is None and v.postgres:   # its own passwords. The real ones never come near a pull request
        files[f"{path}/sealed-secret.yaml"] = outside.seal(
            v.name, {"postgres-password": token_urlsafe(24), "app-password": token_urlsafe(24)}, place(v.name, row.number))
    gh.commit(config.GITOPS_REPO, head, files, f"{v.name}: preview of pull request {row.number}, {digest[7:19]}")


def remove(v, row):
    if row.digest:
        remove_folder(folder(v.name, row.number), f"{v.name}: preview of pull request {row.number} removed")
        row.digest = None


def remove_folder(path, message):
    head = gh.head(config.GITOPS_REPO)
    if found := gh.get(f"/repos/{config.ORG}/{config.GITOPS_REPO}/contents/{path}?ref={head}"):
        gh.commit(config.GITOPS_REPO, head, {f["path"]: None for f in found}, message)


def state(v, row):
    """What the cluster says about this copy: (state, message)."""
    rollout = outside.cluster(f"/apis/argoproj.io/v1alpha1/namespaces/{place(v.name, row.number)}/rollouts/{v.name}")
    if rollout is None or not rollout["spec"]["template"]["spec"]["containers"][0]["image"].endswith(row.digest):
        app = outside.cluster(f"/apis/argoproj.io/v1alpha1/namespaces/argocd/applications/{place(v.name, row.number)}") or {}
        _, denied, why = app.get("status", {}).get("operationState", {}).get("message", "").partition("denied the request: ")
        return ("broken", f"The cluster refused it: {why}") if denied else ("starting", "Waiting for Argo CD to start it")
    status = rollout.get("status", {})
    if status.get("observedGeneration") != str(rollout["metadata"]["generation"]):
        return "starting", None
    phase, message = status.get("phase"), status.get("message")
    return {"Healthy": ("ready", None), "Degraded": ("broken", message)}.get(phase, ("starting", message))
