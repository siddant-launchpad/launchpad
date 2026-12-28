"""A pretend GitHub, registry and cluster around the real engine and a real Postgres.

Every call to the outside goes through World.boundary(), where a test can kill the worker: just before the call,
or just after it took effect but before Launchpad could save that. The second is the dangerous one.
"""
import base64
import json
import re
import time
from datetime import timedelta

import httpx
import psycopg
import pytest
import yaml
from sqlalchemy import text

from core import config, healer, outside, watching
from core.db import Base, Run, Session, engine
from core.github import GitHub
from worker import engine as workflows
from worker import steps


class Killed(BaseException):
    """The worker process is gone. Not an Exception, so no code can catch it by accident."""


class OneAfterTheOther:
    def __init__(self, _):
        self.map = map

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class Healer:
    """The healer's API, and the service whose test switch it repairs."""

    def __init__(self, world):
        self.world, self.stories, self.broken, self.answers, self.state = world, [], None, [], "healed"

    def level(self, target):
        namespace, name = target.split("/")
        if file := self.world.content("launchpad-gitops").get(f"enrolments/{namespace}.{name}.yaml"):
            return yaml.safe_load(file)["level"]
        if not namespace.startswith("svc-"):
            return None
        rollout = self.world.cluster(f"/namespaces/{target.split('/')[0]}/rollouts")
        return steps.level_of(rollout) if rollout else None

    def ask(self, method, path, **more):
        if path.startswith("/protection/"):
            level = self.level(path.removeprefix("/protection/"))
            seen = {"opted_in": True, "level": level, "problem": "", "may_change": True}
            return seen if level else {"opted_in": False}
        if path == "/incidents":
            wanted = more["params"].get("service")
            return [json.loads(json.dumps(i)) for i in self.stories if wanted in (None, i["service"])]
        self.answers.append((path, more["json"]))
        return {"result": "approved"}

    def service(self, job, method, path, **more):
        """The service itself: broken until the healer or the clean-up helps."""
        if path.startswith("/faults/"):
            on = more["params"]["seconds"] > 0
            self.broken = path.split("/")[-1] if on else None
            if on:
                seen = time.time() + 1   # the worker notes the time of the fault only after this call
                known = {"event": "alert_received", "ts": seen, "status": "firing"}
                fix = [{"event": name, "ts": seen + 1, "runbook": "restart-service"}
                       for name in ("action_started", "action_done", "verified")] if self.state == "healed" else []
                self.stories = [{"id": "i1", "started": seen, "alert": "ServiceHighErrorRate", "service": healer.target(job.name),
                                 "state": self.state, "approval": None, "events": [known | {"why": "a reason"}, *fix]}]
        answer = httpx.Response(500 if self.broken and path == "/" else 200, request=httpx.Request(method, "http://x"))
        answer.elapsed = timedelta(0)
        return answer


class World:
    def __init__(self):
        self.repos, self.files, self.log = {}, {}, []
        self.commits, self.trees, self.count = {}, {}, 0
        self.images, self.build, self.kill_at, self.crossed = set(), "success", None, 0
        self.alerts = {}
        self.healer = Healer(self)
        self.pulls = {}
        self.apps = {"rollouts": [("shop", "cart"), ("demo", "api"), ("svc-orders", "orders")],
                     "deployments": [("shop", "mail"), ("kube-system", "coredns")]}
        self.unreachable, self.packages, self.denied, self.tried = set(), 106, None, "new"
        self.container = {"resources": {"limits": {"cpu": "1", "memory": "1Mi"}}, "livenessProbe": {}, "readinessProbe": {},
                          "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True}}
        self.admin_allowed, self.rollout, self.offline = True, {"phase": "Healthy"}, False
        self.make_repo("launchpad-gitops", "")

    def boundary(self, name, act):
        self.crossed += 1
        if self.kill_at == (self.crossed, "before"):
            raise Killed(name)
        if self.offline:
            raise httpx.ConnectError("no network")
        answer = act()
        if self.kill_at == (self.crossed, "after"):
            raise Killed(name)
        return answer

    # ---- GitHub ----
    def sha(self):
        self.count += 1
        return f"{self.count:040x}"

    def make_repo(self, name, description):
        root = self.sha()
        self.commits[root] = {"message": "Initial commit", "parents": [], "files": {"README.md": "x"}}
        self.repos[name] = {"id": 1000 + self.count, "name": name, "description": description, "archived": False,
                            "html_url": f"https://github.com/{config.ORG}/{name}", "head": root}
        self.log.append(f"made {name}")

    def push(self, name, message, files):
        repo, sha = self.repos[name], self.sha()
        self.commits[sha] = {"message": message, "parents": [repo["head"]],
                             "files": self.commits[repo["head"]]["files"] | files}
        repo["head"] = sha
        return sha

    def content(self, name):
        return self.commits[self.repos[name]["head"]]["files"]

    def github(self, request):
        return self.boundary(f"{request.method} {request.url.path}", lambda: self.answer(request))

    def answer(self, request):
        reply = lambda code, body=None: httpx.Response(code, json=body if body is not None else {})  # noqa: E731
        method, path, body = request.method, request.url.path, json.loads(request.content or b"{}")
        if path.endswith("/access_tokens"):
            if "administration" in body.get("permissions", {}) and not self.admin_allowed:
                return reply(422, {"message": "The permissions requested are not granted to this installation."})
            if any(name in self.unreachable for name in body.get("repositories", [])):
                return reply(422, {"message": "There is at least one repository that is not accessible to the installation."})
            return reply(201, {"token": "trimmed" if body else "full"})
        if path == f"/orgs/{config.ORG}/repos":
            if body["name"] in self.repos:
                return reply(422, {"message": "name already exists on this account"})
            self.make_repo(body["name"], body["description"])
            if request.headers["Authorization"] != "Bearer full":   # seen live on 2026-12-23
                self.unreachable.add(body["name"])
            return reply(201, self.repos[body["name"]])
        _, _, _, name, *rest = path.split("/")
        repo, rest = self.repos.get(name), "/".join(rest)
        if repo is None:
            return reply(404, {"message": "Not Found"})
        if method != "GET" and name in self.unreachable:
            return reply(403, {"message": "Resource not accessible by integration"})
        if not rest:
            if method == "DELETE":
                del self.repos[name]
                self.log.append(f"deleted {name}")
            elif method == "PATCH":
                repo["archived"] = body["archived"]
                self.log.append(f"archived {name}")
            return reply(200, repo)
        branch = config.GITOPS_BRANCH if name == config.GITOPS_REPO else "main"
        if "ref" in request.url.params or name == config.GITOPS_REPO and rest.startswith("contents/"):
            assert request.url.params.get("ref") in (branch, *self.commits), f"read from the wrong branch: {request.url}"
        if rest == f"git/ref/heads/{branch}":
            return reply(200, {"object": {"sha": repo["head"]}})
        if rest == "commits":
            found, sha = [], repo["head"]
            while sha:
                commit = self.commits[sha]
                found.append({"sha": sha, "commit": {"message": commit["message"]}, "parents": commit["parents"]})
                sha = commit["parents"][0] if commit["parents"] else None
            return reply(200, found)
        if rest.startswith("git/commits/"):
            return reply(200, {"tree": {"sha": "tree-" + rest.split("/")[-1]}})
        if rest == "git/trees":
            files = dict(self.commits[body["base_tree"][5:]]["files"])
            for entry in body["tree"]:
                if "content" in entry:
                    files[entry["path"]] = entry["content"]
                else:
                    del files[entry["path"]]
            sha = self.sha()
            self.trees[sha] = files
            return reply(201, {"sha": sha})
        if rest == "git/commits":
            sha = self.sha()
            self.commits[sha] = {"message": body["message"], "parents": body["parents"], "files": self.trees[body["tree"]]}
            return reply(201, {"sha": sha})
        if rest == f"git/refs/heads/{branch}":
            if self.commits[body["sha"]]["parents"] != [repo["head"]]:
                return reply(422, {"message": "Update is not a fast forward"})
            repo["head"] = body["sha"]
            self.log.append(f"commit {name}")
            return reply(200)
        if rest == "pulls":
            return reply(200, self.pulls.get(name, []))
        if rest.startswith("contents/"):
            files, wanted = self.content(name), rest.removeprefix("contents/")
            if wanted in files:
                return reply(200, {"content": base64.b64encode(files[wanted].encode()).decode()})
            inside = {f for f in files if f.startswith(wanted + "/")}
            here = {f[len(wanted) + 1:].split("/")[0] for f in inside}
            kind = lambda f: "file" if f"{wanted}/{f}" in files else "dir"  # noqa: E731
            return reply(200, [{"path": f"{wanted}/{f}", "name": f, "type": kind(f)} for f in here]) if inside else reply(404)
        if rest == "actions/workflows/build.yml/runs":
            sha = request.url.params.get("head_sha", repo["head"])
            if request.url.params.get("status", self.build) != self.build:
                return reply(200, {"workflow_runs": []})
            if self.build == "success":
                self.images.add(name)
            return reply(200, {"workflow_runs": [{"id": int(sha, 16), "head_sha": sha, "status": "completed",
                                                  "conclusion": self.build, "html_url": "https://build"}]})
        if rest.endswith("/jobs"):
            ok, built = self.build == "success", ("Build", "Scan (fails)", "Push", "SBOM (all)", "Sign")
            done = {"status": "completed", "started_at": "2026-12-23T10:00:00Z", "completed_at": "2026-12-23T10:00:30Z"}
            return reply(200, {"jobs": [
                done | {"id": 1, "name": "service / test", "conclusion": self.build},
                done | {"id": 2, "name": "service / image", "conclusion": "success" if ok else "skipped", "steps": [
                    done | {"name": st, "conclusion": "success"} for st in built if ok]}]})
        if rest.endswith("/logs"):
            return httpx.Response(200, text="2026-12-23T10:00:00.1234567Z \x1b[32m1 passed\x1b[0m\n")
        raise AssertionError(f"the pretend GitHub doesn't know {method} {path}")

    # ---- registry and cluster ----
    def app(self, namespace, name):
        pod = {"containers": [self.container]}
        return {"metadata": {"namespace": namespace, "name": name}, "spec": {"template": {"spec": pod}}}

    def digest_of(self, commit):
        return "sha256:" + re.sub("[^a-f0-9]", "0", commit).rjust(64, "f")   # the tag of a pull request is pr-7-<commit>

    def cluster(self, path):
        if path in ("/apis/argoproj.io/v1alpha1/rollouts", "/apis/apps/v1/deployments"):
            return {"items": [self.app(*app) for app in self.apps.get(path.split("/")[-1], ())]}
        place = next(part for part in path.split("/") if part.startswith(("svc-", "pre-")))
        name, number = place[4:], None
        if place.startswith("pre-"):
            name, number = place[4:].rsplit("-", 1)
        folder = f"previews/{name}-pr-{number}" if number else f"services/{name}"
        values = self.content("launchpad-gitops").get(f"{folder}/values.yaml")
        if values is None:
            return None
        if "/namespaces/svc-" in path and "rollouts" not in path:
            return {}
        if "applications" in path:
            return {"status": {"sync": {"status": "Synced", "revisions": ["chart", "new"]}, "health": {"status": "Healthy"},
                               "operationState": {"message": self.denied or "successfully synced",
                                                  "syncResult": {"revisions": ["chart", self.tried]}}}}
        if self.denied:
            return None
        container = {"image": "x@" + steps.DIGEST.search(values)[0]} | self.container
        names = ",".join(yaml.safe_load(values).get("dependsOn", []))
        notes = {"selfheal.launchpad/depends-on": names} if names else {}
        healing, labels = yaml.safe_load(values).get("healing") or {}, {}
        if healing.get("enabled"):
            labels["selfheal.launchpad/enabled"] = "true"
            notes["selfheal.launchpad/level"] = healing["level"]
        if (yaml.safe_load(values).get("faults") or {}).get("enabled"):
            container["env"] = [{"name": "FAULTS_TOKEN"}]
        return {"metadata": {"generation": 2, "annotations": notes, "labels": labels},
                "status": {"observedGeneration": "2"} | self.rollout,
                "spec": {"template": {"spec": {"securityContext": {"runAsNonRoot": True}, "containers": [container]}}}}


def stand_ins(w, monkeypatch):
    """Put the pretend world in the place of GitHub, the registry, the cluster and the healer. Also for e2e/stage.py."""
    wrap = lambda name, act: lambda *a, **more: w.boundary(name, lambda: act(*a, **more))  # noqa: E731
    monkeypatch.setattr(outside, "image_exists", wrap("image_exists", lambda name: name in w.images))
    monkeypatch.setattr(outside, "image_digest", wrap("image_digest", lambda name, tag: w.digest_of(tag)))
    monkeypatch.setattr(outside, "verify_signature", wrap("verify", lambda *a, **more: None))
    monkeypatch.setattr(outside, "sbom_packages", wrap("sbom", lambda *a: w.packages))
    monkeypatch.setattr(outside, "seal", wrap("seal", lambda name, values, namespace=None: json.dumps(
        {"kind": "SealedSecret", "spec": {"encryptedData": {key: f"sealed {key}" for key in sorted(values)}}})))
    monkeypatch.setattr(outside, "cluster", wrap("cluster", w.cluster))
    monkeypatch.setattr(watching, "alerts", wrap("alerts", lambda: w.alerts))
    monkeypatch.setattr(watching, "measured", lambda: {("svc-orders", "orders"): "api", ("shop", "cart"): "api"})
    monkeypatch.setattr(healer, "ask", lambda *a, **more: w.boundary("healer", lambda: w.healer.ask(*a, **more)))
    monkeypatch.setattr(steps, "call_service", lambda *a, **more: w.boundary("service", lambda: w.healer.service(*a, **more)))
    monkeypatch.setattr(steps, "faults_token", lambda name: f"token of {name}")
    monkeypatch.setattr(steps, "ThreadPoolExecutor", OneAfterTheOther)   # a killed worker has no other threads
    fresh = GitHub(transport=httpx.MockTransport(w.github))
    monkeypatch.setattr(GitHub, "_new_token", lambda self, **limits: self._check(self.http.post(
        "/app/installations/1/access_tokens", json=limits))["token"])
    monkeypatch.setattr(steps, "gh", fresh)
    monkeypatch.setattr("worker.main.gh", fresh)
    monkeypatch.setattr("worker.previews.gh", fresh)


@pytest.fixture
def world(monkeypatch):
    w = World()
    stand_ins(w, monkeypatch)
    with engine.begin() as c:
        c.execute(text("TRUNCATE services, runs, steps, logs, logins, audit, apps, previews RESTART IDENTITY CASCADE"))
    return w


@pytest.fixture(scope="session", autouse=True)
def tables():
    url = engine.url
    with psycopg.connect(host=url.host, port=url.port, user=url.username, password=url.password, dbname="launchpad",
                         autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {url.database} WITH (FORCE)")
        c.execute(f"CREATE DATABASE {url.database}")
    Base.metadata.create_all(engine)


def work(limit=200):
    """Run the worker until nothing is left to do, without the waiting times."""
    for _ in range(limit):
        with engine.begin() as c:
            c.execute(text("UPDATE runs SET run_after = now()"))
        if not workflows.tick():
            return
    raise AssertionError("the run never ended")


def run_of(run_id):
    with Session() as s:
        run = s.get(Run, run_id)
        _ = run.service, run.steps
        return run
