"""The steps. Each can be killed at any point and repeated, so each first looks for its own earlier work.

Launchpad recognises its work by the run id: it is in the repo's description, in the commit messages and in values.yaml.
"""
import hashlib
import hmac
import json
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_urlsafe

import httpx
import yaml

from core import config, healer, outside
from core.errors import NotYet, Permanent
from core.github import GitHub, GitHubError

gh = GitHub()
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
CONTRACT = "selfheal.launchpad"   # the prefix of labels and annotations, docs/healing-contract.md
KINDS = {"python-api": "api", "python-worker": "worker"}


def folder(name, file):
    return f"services/{name}/{file}"


def signed_by(job):
    return f"Launchpad-Run: {job.run_id}"


# ---- create ----
def check(job):
    """Nothing with this name may exist yet. After this, whatever carries our run id is ours."""
    name = job.name
    if gh.repo(name):
        raise Permanent(f"A GitHub repo named {name} already exists. Launchpad didn't touch it.")
    if outside.image_exists(name):
        raise Permanent(f"An image named {name} was published before, and GitHub would refuse a new repo's uploads to it.")
    if gh.read(config.GITOPS_REPO, folder(name, "values.yaml"), config.GITOPS_BRANCH) is not None:
        raise Permanent(f"The GitOps repo already has a service named {name}.")
    if outside.cluster(f"/api/v1/namespaces/svc-{name}") is not None:
        raise Permanent(f"The cluster already has a namespace named svc-{name}.")


def repo(job):
    description = f"Made by Launchpad from the {job.template} template (run {job.run_id})"
    try:
        made = gh.call("POST", f"/orgs/{config.ORG}/repos", {
            "name": job.name, "description": description, "visibility": "public", "auto_init": True,
            "has_wiki": False, "has_projects": False, "delete_branch_on_merge": True},
            all_rights=True)   # with a token that has fewer rights, GitHub doesn't put the new repo on the App's list
    except GitHubError as exc:
        made = gh.repo(job.name) if exc.status == 422 else None
        if made is None:
            raise
        if job.run_id not in (made["description"] or ""):
            raise Permanent(f"A GitHub repo named {job.name} appeared meanwhile. Launchpad didn't touch it.") from exc
    if not gh.can_reach(job.name):
        raise NotYet(f"Waiting for GitHub to give the Launchpad App access to {made['html_url']}")
    return {"repo_id": made["id"], "repo_url": made["html_url"]}


def code(job):
    commits = gh.call("GET", f"/repos/{config.ORG}/{job.name}/commits?sha=main&per_page=30")
    done = next((c["sha"] for c in commits if signed_by(job) in c["commit"]["message"]), None)
    if done:
        return {"commit": done}
    with tempfile.TemporaryDirectory() as made:
        subprocess.run([config.TEMPLATES / "render.sh", job.template, job.name, made], check=True, timeout=30)
        files = {str(p.relative_to(made)): p.read_text() for p in sorted(Path(made).rglob("*")) if p.is_file()}
    # The comment under a pull request names this Launchpad's addresses, and the template has the laptop's
    here = {"http://launchpad.localhost": config.PUBLIC_URL,
            "http://$SERVICE-pr-$PR.localhost": config.SERVICE_URL.format("$SERVICE-pr-$PR")}
    for laptop, address in here.items():
        files[".github/workflows/build.yml"] = files[".github/workflows/build.yml"].replace(laptop, address)
    message = f"Starter code from the {job.template} template\n\n{signed_by(job)}"
    return {"commit": gh.commit(job.name, commits[0]["sha"], files, message)}


def build(job):
    runs = gh.builds(job.name, f"head_sha={job.data['commit']}")
    if not runs:
        raise NotYet("Waiting for GitHub to start the build", 5)
    run = runs[0]
    if run["status"] != "completed":
        raise NotYet(f"The build is {run['status'].replace('_', ' ')}: {run['html_url']}", 10)
    if run["conclusion"] != "success":
        raise Permanent(f"The build ended with '{run['conclusion']}': {run['html_url']}")
    return {"build_id": run["id"], "build_url": run["html_url"]}


PARTS = [("Test", "test"), ("Build", "image"), ("Scan", "image"), ("Push", "image"), ("SBOM", "image"), ("Sign", "image")]
NOISE = re.compile(r"\x1b\[[0-9;]*m|\x00|^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ", re.MULTILINE)
LOG_SIZE = 100_000


def progress(thing):
    if thing.get("status") != "completed":
        return "running" if thing.get("status") == "in_progress" else "waiting"
    return {"success": "done", "skipped": "skipped"}.get(thing["conclusion"], "failed")


def build_parts(job):
    """What GitHub reports about the build: its parts, and the ids of the jobs that have ended."""
    runs = gh.builds(job.name, f"head_sha={job.data['commit']}")
    if not runs:   # not started yet, or the repo is gone again
        return [], {}
    jobs = {found["name"].split(" / ")[-1]: found for found in gh.jobs(job.name, runs[0]["id"])}
    parts = []
    for name, job_name in PARTS:
        inside = jobs.get(job_name, {})
        part = inside if job_name == "test" else next((st for st in inside.get("steps", []) if st["name"].startswith(name)), {})
        # A job that is skipped, or that stops early, never lists its later steps
        status = progress(part) if part or inside.get("status") != "completed" else "skipped"
        parts.append({"name": name, "job": job_name, "status": status, "started_at": part.get("started_at"),
                      "finished_at": part.get("completed_at")})
    return parts, {name: found["id"] for name, found in jobs.items() if progress(found) in ("done", "failed")}


def build_log(job, job_id):
    text = gh.log(job.name, job_id)
    return text and NOISE.sub("", text)[-LOG_SIZE:]


# ---- create, release and rollback ----
def image(job):
    """The tag only finds the image. The signature proves that our workflow built it from this commit.
    A rollback already knows the exact image."""
    digest = job.data.get("digest") or outside.image_digest(job.name, job.data["commit"])
    if digest is None:
        raise NotYet("The image isn't in the registry, or isn't public", 10)
    if not DIGEST.fullmatch(digest):   # an empty digest in GitOps once stopped a release
        raise RuntimeError("The registry gave no usable digest")
    outside.verify_signature(job.name, digest, job.data["commit"])
    return {"digest": digest}


def gitops(job):
    head = gh.head(config.GITOPS_REPO)
    path, digest = folder(job.name, "values.yaml"), job.data["digest"]
    values = gh.read(config.GITOPS_REPO, path, head)
    if values and job.kind == "create" and job.run_id not in values:
        raise Permanent(f"The GitOps repo already has a service named {job.name}. Launchpad didn't touch it.")
    if values and digest in values:
        return
    if job.kind == "create":
        files = new_service(job)
    elif values:
        files = {path: DIGEST.sub(digest, values, count=1)}
    else:
        raise Permanent(f"The GitOps repo has no service named {job.name}.")
    gh.commit(config.GITOPS_REPO, head, files, f"{job.name}: {job.kind} {digest[7:19]}\n\n{signed_by(job)}")


def new_service(job):
    secrets = {"postgres-password": token_urlsafe(24), "app-password": token_urlsafe(24)} if job.postgres else {}
    values = f"""\
# Made by Launchpad (run {job.run_id}). Settings are explained in launchpad/charts/service/values.yaml
kind: {KINDS[job.template]}
chart: {config.CHART_COMMIT}   # this service's chart version, so a chart change never releases every service at once
image: {{ repository: ghcr.io/{config.ORG}/{job.name}, digest: "{job.data['digest']}" }}
postgres: {{ enabled: {str(job.postgres).lower()} }}
valkey: {{ enabled: {str(job.valkey).lower()} }}
"""
    files = {folder(job.name, "values.yaml"): values}
    if secrets:
        files[folder(job.name, "sealed-secret.yaml")] = outside.seal(job.name, secrets)
    return files


def refusal(app):
    """Why the cluster's rules refused the last deploy. Argo CD tries again by itself, so this may still pass."""
    status = app.get("status", {})
    last = status.get("operationState", {})
    if (last.get("syncResult") or {}).get("revisions") != status.get("sync", {}).get("revisions"):
        return None   # that was about an older commit
    _, denied, why = last.get("message", "").partition("denied the request: ")
    return f"The cluster refused this version: {why}" if denied else None


def healthy(job):
    name = job.name
    app = outside.cluster(f"/apis/argoproj.io/v1alpha1/namespaces/argocd/applications/svc-{name}") or {}
    rollout = outside.cluster(f"/apis/argoproj.io/v1alpha1/namespaces/svc-{name}/rollouts/{name}")
    if rollout is None:
        raise NotYet(refusal(app) or "Waiting for Argo CD to pick up the commit")
    status = rollout.get("status", {})
    if (not rollout["spec"]["template"]["spec"]["containers"][0]["image"].endswith(job.data["digest"])
            or status.get("observedGeneration") != str(rollout["metadata"]["generation"])):
        raise NotYet(refusal(app) or "Waiting for Argo CD to deploy this version")
    # A first version has nothing to fall back to and may only be waiting for its database, so there only time decides
    if status.get("abort") and job.kind != "create":
        raise Permanent(f"The new version was stopped: {status.get('message')}")
    if "ProgressDeadlineExceeded" in status.get("message", ""):   # only a first version gets here
        raise NotYet("The first pod takes longer than usual to start. On a slow connection, its image may still be "
                     "downloading. Launchpad keeps waiting")
    if status.get("phase") != "Healthy":
        raise NotYet(f"{status.get('phase', 'Starting')}: {status.get('message', 'waiting for the first pod')}")
    state = [app.get("status", {}).get(key, {}).get("status") for key in ("sync", "health")]
    if state != ["Synced", "Healthy"]:
        raise NotYet(f"The new version runs. Argo CD says: {state[0]}, {state[1]}")


# ---- settings ----
def change_values(job, change, message, more=()):
    """Change one-line settings in the service's values.yaml: {key: new value, or None to take the line out}."""
    head = gh.head(config.GITOPS_REPO)
    path = folder(job.name, "values.yaml")
    values = gh.read(config.GITOPS_REPO, path, head)
    if values is None:
        raise Permanent(f"The GitOps repo has no service named {job.name}.")
    text = values
    for key, value in change(yaml.safe_load(values)).items():
        text = re.sub(rf"^{key}:.*\n?", "", text, flags=re.MULTILINE)
        if value is not None:
            text = text.rstrip("\n") + f"\n{key}: {json.dumps(value)}\n"
        try:
            fits = yaml.safe_load(text).get(key) == value
        except yaml.YAMLError:
            fits = False
        if not fits:
            raise Permanent(f"{path} in the GitOps repo was edited by hand, and Launchpad can't change {key} in there.")
    files = dict(more) | ({path: text} if text != values else {})
    if files:
        gh.commit(config.GITOPS_REPO, head, files, f"{job.name}: {message}\n\n{signed_by(job)}")


def with_level(level):
    def change(values):
        # Limits that somebody set by hand stay
        kept = {k: v for k, v in (values.get("healing") or {}).items() if k not in ("enabled", "level")}
        return {"healing": {"enabled": True, "level": level} | kept if level else {"enabled": False} | kept if kept else None}
    return change


def faults_token(name):
    """The service's test switches open with this. Made from Launchpad's own key, so it needs no place to be kept."""
    return hmac.new(config.GITHUB_KEY_FILE.read_bytes(), f"faults:{name}".encode(), hashlib.sha256).hexdigest()


def with_token(job):
    """The service's sealed secret, with the token added. Other passwords in it stay as they are: nobody can read them."""
    path = folder(job.name, "sealed-secret.yaml")
    sealed = yaml.safe_load(outside.seal(job.name, {"faults-token": faults_token(job.name)}))
    if old := gh.read(config.GITOPS_REPO, path, config.GITOPS_BRANCH):
        old = yaml.safe_load(old)
        old["spec"]["encryptedData"] |= sealed["spec"]["encryptedData"]
        sealed = old
    return {path: yaml.safe_dump(sealed, sort_keys=False, width=10**6)}


def apply_settings(job, wanted):
    if "depends_on" in wanted:
        names = wanted["depends_on"]
        change_values(job, lambda _: {"dependsOn": names or None}, f"depends on {', '.join(names) or 'nothing'}")
    elif "healing" in wanted:
        change_values(job, with_level(wanted["healing"]), f"healing {wanted['healing'] or 'off'}")
    else:
        on = wanted["tests"]
        change_values(job, lambda _: {"faults": {"enabled": True} if on else None}, f"test switches {'on' if on else 'off'}",
                      with_token(job) if on else {})


def settings(job):
    apply_settings(job, job.data)


def depends_on(rollout):
    text = rollout["metadata"].get("annotations", {}).get(f"{CONTRACT}/depends-on", "")
    return [name for name in text.split(",") if name]


def level_of(rollout):
    """The healing level the cluster shows. None: it has not opted in."""
    meta = rollout["metadata"]
    if meta.get("labels", {}).get(f"{CONTRACT}/enabled") != "true":
        return None
    return meta.get("annotations", {}).get(f"{CONTRACT}/level", "watch")


def test_safe(rollout):
    env = rollout["spec"]["template"]["spec"]["containers"][0].get("env", [])
    return any(entry["name"] == "FAULTS_TOKEN" for entry in env)


def applied(job):
    rollout = outside.cluster(f"/apis/argoproj.io/v1alpha1/namespaces/svc-{job.name}/rollouts/{job.name}")
    waiting = NotYet("Waiting for Argo CD to apply the commit")
    if rollout is None:
        raise waiting
    if "depends_on" in job.data:
        if depends_on(rollout) != job.data["depends_on"]:
            raise waiting
    elif "healing" in job.data:
        if level_of(rollout) != job.data["healing"]:
            raise waiting
        seen = healer.protection(healer.target(job.name), job.data["healing"])
        if job.data["healing"] and not seen["confirmed"]:
            raise NotYet(seen["problem"])
    else:   # this one starts a new pod
        status = rollout.get("status", {})
        if test_safe(rollout) != job.data["tests"] or status.get("observedGeneration") != str(rollout["metadata"]["generation"]):
            raise waiting
        if status.get("abort"):
            raise Permanent(f"The new pod was stopped: {status.get('message')}")
        if status.get("phase") != "Healthy":
            raise NotYet(f"{status.get('phase', 'Starting')}: {status.get('message', 'waiting for the new pod')}")


# ---- test protection ----
def call_service(job, method, path, **more):
    return httpx.request(method, f"http://{job.name}.svc-{job.name}:8000{path}", timeout=8, **more)


def switch(job, seconds):
    r = call_service(job, "POST", f"/faults/{job.data['fault']}", params={"seconds": seconds},
                     headers={"X-Fault-Token": faults_token(job.name)})
    if r.status_code in (403, 404):
        raise Permanent(f"{job.name} doesn't accept the test switch. Switch tests off and on again in its settings.")
    r.raise_for_status()


def use_it(job, times=12):
    """What its users would do meanwhile. Without requests there is nothing to notice. Counts the good, quick answers."""
    if job.template == "python-worker":
        return times if all(call_service(job, "POST", "/jobs", json={"test": True}).is_success for _ in range(2)) else 0

    def once(_):
        try:
            answer = call_service(job, "GET", "/")
            return answer.is_success and answer.elapsed.total_seconds() < 1
        except httpx.HTTPError:
            return False
    with ThreadPoolExecutor(4) as pool:
        return sum(pool.map(once, range(times)))


def break_it(job):
    """The switch ends by itself after 9 minutes, whatever happens to Launchpad."""
    switch(job, 540)
    return {"broken_at": time.time()}


def story(job):
    """The healer's incident about this test, or None."""
    found = [i for i in healer.incidents(healer.target(job.name)) if i["started"] > job.data["broken_at"]]
    return found[-1] if found else None


def noticed(job):
    use_it(job)
    if not (seen := story(job)):
        raise NotYet("Its users get bad answers. Waiting for the alert", 2)
    return {"incident": seen["id"], "noticed_after": round(seen["started"] - job.data["broken_at"])}


def repaired(job):
    use_it(job)
    seen = next((i for i in healer.incidents(healer.target(job.name)) if i["id"] == job.data["incident"]), None)
    if seen is None:
        raise NotYet("Waiting for the healer")
    after = round(seen["events"][-1]["ts"] - job.data["broken_at"])
    if seen["state"] == "healed":
        return {"repaired_after": after, "outcome": "It was repaired, and the alert stayed clear for a minute."}
    if seen["state"] == "asking":
        raise NotYet("The healer has a fix and waits for your answer on the Incidents page", 5)
    if seen["state"] in ("needs_human", "rejected", "over"):
        why = next((e.get("why") or e.get("reason") or e.get("error") for e in reversed(seen["events"])
                    if e.get("why") or e.get("reason") or e.get("error")), "it gave no reason")
        if job.data["level"] == "watch":
            return {"outcome": f"It was noticed and explained, and nothing was changed: {why}"}
        raise Permanent(f"The healer did not repair it: {why}")
    raise NotYet("The healer is at work", 3)


def clean_up(job):
    """Switch the fault off, whatever the healer did, and see that the service is well."""
    switch(job, 0)
    if job.template != "python-worker" and use_it(job, 8) < 8:
        raise NotYet(f"Waiting until {job.name} answers well again", 3)


# ---- undo and delete ----
def restore(job):
    """After a stopped change: Git must name what is really running."""
    if job.kind == "settings":
        return apply_settings(job, job.data["before"])
    head = gh.head(config.GITOPS_REPO)
    path = folder(job.name, "values.yaml")
    values = gh.read(config.GITOPS_REPO, path, head)
    if values and job.data["digest"] in values:
        gh.commit(config.GITOPS_REPO, head, {path: values.replace(job.data["digest"], job.live_digest)},
                  f"{job.name}: back to {job.live_digest[7:19]}\n\n{signed_by(job)}")


def remove_gitops(job):
    head = gh.head(config.GITOPS_REPO)
    files = gh.get(f"/repos/{config.ORG}/{config.GITOPS_REPO}/contents/services/{job.name}?ref={head}")
    if not files:
        return
    if job.kind == "create" and job.run_id not in gh.read(config.GITOPS_REPO, folder(job.name, "values.yaml"), head):
        return {"gitops_note": "The GitOps folder isn't from this run. Launchpad left it alone."}
    gh.commit(config.GITOPS_REPO, head, {f["path"]: None for f in files}, f"{job.name}: {job.kind} undone\n\n{signed_by(job)}"
              if job.kind == "create" else f"{job.name}: deleted\n\n{signed_by(job)}")


def wait_gone(job):
    """Argo CD removes the namespace, and the service's data with it."""
    if outside.cluster(f"/api/v1/namespaces/svc-{job.name}") is not None:
        raise NotYet(f"Waiting for Argo CD to remove the namespace svc-{job.name}")


def remove_repo(job):
    """Archive it. Only an undo deletes one, and only if it holds nothing but our starter code."""
    found = gh.repo(job.name)
    if found is None:
        return
    if found["id"] != job.repo_id and not (job.kind == "create" and job.run_id in (found["description"] or "")):
        return {"repo_note": f"The repo {job.name} isn't the one Launchpad made. Launchpad left it alone."}
    if found["archived"]:
        return {"repo_note": f"{found['html_url']} is archived"}
    path = f"/repos/{config.ORG}/{found['name']}"
    try:
        if job.kind == "create" and only_starter_code(job):
            gh.call("DELETE", path, admin_of=found["name"])
            return {"repo_note": "The repo is deleted. It held only the starter code."}
        gh.call("PATCH", path, {"archived": True}, admin_of=found["name"])
    except (Permanent, GitHubError) as exc:
        if isinstance(exc, GitHubError) and exc.status != 422:
            raise
        raise Permanent(f"{found['html_url']} is still there, archive or delete it by hand. {exc}") from exc
    return {"repo_note": f"{found['html_url']} is archived"}


def only_starter_code(job):
    commits = gh.call("GET", f"/repos/{config.ORG}/{job.name}/commits?sha=main&per_page=3")
    ours = all(not c["parents"] or signed_by(job) in c["commit"]["message"] for c in commits)
    return ours and not outside.image_exists(job.name)
