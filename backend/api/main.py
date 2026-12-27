"""The Launchpad API and the website. They only read and write the database: the worker holds the GitHub key and does the work."""
import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.exc import DataError

from api import auth
from api.auth import Admin, Developer, Viewer
from core import config, healer, names, watching
from core.db import App, Audit, Log, Preview, Run, Service, Session
from worker import engine

# No docs page: FastAPI's runs a script from a CDN, at the address where people are signed in
app = FastAPI(title="Launchpad", docs_url=None, openapi_url="/api/openapi.json", redoc_url=None)
app.include_router(auth.router)
HEALTH = {"Healthy": "healthy", "Progressing": "recovering", "Paused": "recovering"}
BUSY = {"create": "launching", "release": "releasing", "rollback": "rolling back", "drill": "being tested",
        "delete": "deleting"}
Hours = Annotated[int, Query(ge=1, le=48)]   # Prometheus and Loki keep two days


class NewService(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    template: Literal["python-api", "python-worker"]
    postgres: bool = False
    valkey: bool = False

    @field_validator("name")
    @classmethod
    def allowed(cls, name):
        if problem := names.problem(name):
            raise ValueError(problem)
        return name


class Confirmation(BaseModel):
    confirm: str


class Target(BaseModel):
    run: str   # the run that put this version live


class Dependencies(BaseModel):
    depends_on: list[str]


class Healing(BaseModel):
    level: Literal["watch", "ask", "auto"] | None   # null = off


class Tests(BaseModel):
    on: bool


class Drill(BaseModel):
    fault: Literal["errors", "latency", "stuck"]


class Answer(BaseModel):
    approve: bool


def show_run(run):
    return {"id": run.id, "service": run.service.name, "kind": run.kind, "status": run.status, "actor": run.actor,
            "error": run.error, "leftovers": run.leftovers, "data": run.data, "parts": run.parts,
            "created_at": run.created_at, "finished_at": run.finished_at,
            "steps": [{"name": step.name, "status": step.status, "attempts": step.attempts, "message": step.error,
                       "result": step.result, "started_at": step.started_at, "finished_at": step.finished_at}
                      for step in run.steps]}


def health(v, active):
    """One word, for one badge. What Launchpad is doing right now explains more than what the cluster sees."""
    if v.status == "stuck":
        return "stuck", "A cleanup could not finish. Deleting it again retries."
    if active and active.kind in BUSY:
        return BUSY[active.kind], None
    if v.phase_at is None or datetime.now(UTC) - v.phase_at > timedelta(minutes=1):
        return "unknown", "The worker hasn't reported for over a minute."
    word = HEALTH.get(v.phase, "unhealthy")
    if word != "healthy":
        return word, v.phase_message
    if v.alerts is None:
        return "unknown", "It runs, but Prometheus doesn't answer. So nobody knows whether an alert fires."
    # The error budget is about the last hours, not about now
    now = [a for a in v.alerts if a["name"] != "ServiceErrorBudgetBurn"]
    return ("alerting", now[0]["summary"]) if now else (word, v.phase_message)


def scorecard(v):
    """Per check: true, false, or null for not checked yet. The pipeline scans before it signs, so its signature proves both."""
    image = v.security if v.digest and v.security.get("digest") == v.digest else {}
    return {"signed": image.get("signed"), "scanned": image.get("signed"),
            "sbom": image["packages"] is not None if image else None, "packages": image.get("packages"),
            **{check: v.security.get(check) for check in ("limits", "probes", "locked")}}


def protection(v):
    """How it is protected, and what a healer needs to do its work. None = not checked yet."""
    p, sec = v.protection, v.security
    return {"level": p.get("level"), "confirmed": p.get("confirmed", False), "problem": p.get("problem"),
            "readiness": {"rollout": True if v.phase else None, "probes": sec.get("probes"), "limits": sec.get("limits"),
                          "metrics": p.get("measured"), "tests": p.get("test_safe")}}


def show_service(s, v, user):
    latest = s.scalar(select(Run).where(Run.service_id == v.id).order_by(Run.created_at.desc()).limit(1))
    word, message = health(v, latest if latest and latest.finished_at is None else None)
    return {"health": word, "health_message": message, "may_manage": user.may_manage(v),
            "name": v.name, "template": v.template, "postgres": v.postgres, "valkey": v.valkey, "owner": v.owner,
            "status": v.status, "commit": v.commit, "digest": v.digest, "created_at": v.created_at,
            "security": scorecard(v), "failed_build": v.failed_build, "depends_on": v.depends_on, "alerts": v.alerts,
            "protection": protection(v),
            "url": config.SERVICE_URL.format(v.name) if v.template == "python-api" else None,
            "repo": f"https://github.com/{config.ORG}/{v.name}", "latest_run": latest and show_run(latest)}


def find(s, name, lock=False):
    query = select(Service).where(Service.name == name, Service.status != "gone")
    v = s.scalar(query.with_for_update() if lock else query)
    if v is None:
        raise HTTPException(404, f"There is no service named {name}.")
    return v


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def readyz():
    with Session() as s:
        s.execute(select(Service).limit(1))   # all columns, so it waits for the worker's migration
    return {"status": "ready"}


@app.get("/api/services")
def list_services(user: Viewer):
    with Session() as s:
        found = s.scalars(select(Service).where(Service.status != "gone").order_by(Service.name))
        return [show_service(s, v, user) for v in found]


@app.get("/api/services/{name}")
def get_service(name: str, user: Viewer):
    with Session() as s:
        return show_service(s, find(s, name), user)


@app.get("/api/services/{name}/runs")
def list_runs(name: str, _: Viewer):
    with Session() as s:
        v = find(s, name)
        return [show_run(run) for run in s.scalars(select(Run).where(Run.service_id == v.id)
                                                   .order_by(Run.created_at.desc()).limit(50))]


@app.get("/api/activity")
def activity(_: Viewer):
    with Session() as s:
        return [{"id": a.id, "at": a.at, "actor": a.actor, "action": a.action, "service": a.service, "detail": a.detail}
                for a in s.scalars(select(Audit).order_by(Audit.id.desc()).limit(200))]


@app.get("/api/runs/{run_id}")
def get_run(run_id: str, _: Viewer):
    with Session() as s:
        if run := s.get(Run, run_id):
            return show_run(run)
    raise HTTPException(404, "There is no such run.")


@app.get("/api/runs/{run_id}/log/{job}")
def get_log(run_id: str, job: str, _: Viewer):
    with Session() as s:
        if found := s.get(Log, (run_id, job)):
            return PlainTextResponse(found.text)
    raise HTTPException(404, "There is no log yet. GitHub gives it out when the job has ended.")


@app.get("/api/runs/{run_id}/events")
async def follow_run(run_id: str, request: Request, user: Viewer):
    """Server-Sent Events: the run, again whenever it changed, until it has ended."""
    await run_in_threadpool(get_run, run_id, user)   # 404 before the stream starts

    async def stream():
        last = None
        while True:
            try:
                await run_in_threadpool(auth.signed_in, request)   # signed out meanwhile: stop telling
            except HTTPException:
                return
            run = jsonable_encoder(await run_in_threadpool(get_run, run_id, user))
            yield f"data: {json.dumps(run)}\n\n" if run != last else ": still here\n\n"
            last = run
            if run["finished_at"]:
                return
            await asyncio.sleep(1)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@app.get("/api/names")
def check_name(name: str, _: Viewer):
    """Why this name can't be used, or null. For the form: creating checks it all again."""
    with Session() as s:
        taken = s.scalar(select(Service.id).where(Service.name == name, Service.status != "gone"))
        # Its archived repo and its images still hold the name. A launch that was undone has no delete run
        deleted = s.scalar(select(Run.id).join(Run.service).where(Service.name == name, Run.kind == "delete").limit(1))
    return {"problem": names.problem(name) or (f"There is already a service named {name}." if taken else
            f"A deleted service was named {name}. Its repo and images keep the name: choose another." if deleted else None)}


@app.post("/api/services", status_code=202)
def create_service(new: NewService, user: Developer, response: Response):
    """Starts the launch and answers at once. The same request again returns the same run."""
    actor = user.login
    valkey = new.valkey or new.template == "python-worker"   # a worker's queue lives there
    with Session.begin() as s:
        s.execute(text("SELECT pg_advisory_xact_lock(1)"))   # one create request at a time, or two could pass the limit
        v = s.scalar(select(Service).where(Service.name == new.name, Service.status != "gone"))
        if v:
            run = s.scalar(select(Run).where(Run.service_id == v.id, Run.kind == "create"))
            same = (v.template, v.postgres, v.valkey, v.owner) == (new.template, new.postgres, valkey, actor)
            if run and same and v.status in ("creating", "live"):
                response.status_code = 200
                return show_run(run)
            raise HTTPException(409, f"There is already a service named {new.name}.")
        if s.scalar(select(func.count()).select_from(Service).where(Service.status != "gone")) >= config.MAX_SERVICES:
            raise HTTPException(409, f"The limit is {config.MAX_SERVICES} services, to protect the laptop's memory."
                                     " Delete one first.")
        v = Service(name=new.name, template=new.template, postgres=new.postgres, valkey=valkey, owner=actor, status="creating")
        run = engine.start(s, v, "create", actor)
        s.flush()
        s.refresh(run)
        return show_run(run)


@app.get("/api/services/{name}/deletion")
def explain_deletion(name: str, _: Viewer):
    """What a delete would do, to show before asking for the confirmation."""
    with Session() as s:
        v = find(s, name)
        callers = [other.name for other in s.scalars(select(Service).where(Service.status != "gone").order_by(Service.name))
                   if name in other.depends_on]
    stores = " and ".join(label for label, has in (("Postgres", v.postgres), ("Valkey", v.valkey)) if has)
    return {"confirm": name, "will": [
        *([f"Take {name} away from the services that need it: {', '.join(callers)}."] if callers else []),
        f"Stop {name} and remove its namespace svc-{name} from the cluster.",
        f"Permanently delete the data in its {stores}. There is no backup." if stores else "It has no stored data to lose.",
        f"Archive the GitHub repo {config.ORG}/{name}: read only, and you can unarchive it on GitHub.",
        "Keep its published images on GitHub. Because of that, the name can't be used for a new service."]}


@app.delete("/api/services/{name}", status_code=202)
def delete_service(name: str, body: Confirmation, user: Developer):
    if body.confirm != name:
        raise HTTPException(422, f"To delete {name}, type its name exactly.")
    with Session.begin() as s:
        v = find(s, name, lock=True)
        if not user.may_manage(v):
            raise HTTPException(403, f"{name} belongs to {v.owner}. Only its owner or an admin can delete it.")
        if active := engine.active_run(s, v):
            if active.kind == "delete":
                return show_run(active)
            raise HTTPException(409, f"Wait until the running {active.kind} of {name} has ended.")
        v.status = "deleting"
        run = engine.start(s, v, "delete", user.login)
        s.flush()
        s.refresh(run)
        return show_run(run)


def watched(ask, *args):
    try:
        return ask(*args)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "The cluster's monitoring doesn't answer. The service itself may be fine.") from exc


@app.get("/api/services/{name}/metrics")
def get_metrics(name: str, _: Viewer, hours: Hours = 1):
    with Session() as s:
        v = find(s, name)
    return watched(watching.metrics, v.name, v.template, hours)


@app.get("/api/services/{name}/logs")
def get_logs(name: str, _: Viewer, hours: Hours = 1, search: Annotated[str, Query(max_length=200)] = "", problems: bool = False):
    with Session() as s:
        v = find(s, name)
    return watched(watching.logs, v.name, hours, search, problems)


def earlier_version(s, v, run_id):
    """The run that put an earlier version live. Only a version that was healthy before is offered."""
    run = s.get(Run, run_id)
    if run is None or run.service_id != v.id or run.kind not in engine.VERSIONED or run.status != "succeeded":
        raise HTTPException(404, f"{v.name} has no such earlier version.")
    if run.data["digest"] == v.digest:
        raise HTTPException(409, "This version is live already.")
    return run


@app.get("/api/services/{name}/rollback/{run_id}")
def explain_rollback(name: str, run_id: str, _: Viewer):
    """What a rollback would do, to show before asking for the confirmation."""
    with Session() as s:
        v = find(s, name)
        to = earlier_version(s, v, run_id).data
    return {"from": {"commit": v.commit, "digest": v.digest}, "to": {"commit": to["commit"], "digest": to["digest"]}, "will": [
        f"Commit the earlier image to services/{name}/values.yaml in {config.GITOPS_REPO}. Nothing else in there changes.",
        "Start that image and stop the one that runs now. The old one keeps answering until the new one is ready.",
        "Leave the code alone. The next push to main releases again, so fix the fault there first.",
        *(["Leave the data in Postgres as it is. The earlier version must be able to read it."] if v.postgres else [])]}


def start_change(s, name, user, kind, data):
    """Start a run that changes a live service, for its owner or an admin. `data` gets the service."""
    v = find(s, name, lock=True)
    if not user.may_manage(v):
        raise HTTPException(403, f"{name} belongs to {v.owner}. Only its owner or an admin can change it.")
    if active := engine.active_run(s, v):
        raise HTTPException(409, f"Wait until the running {active.kind} of {name} has ended.")
    if v.status != "live":
        raise HTTPException(409, f"{name} is not live.")
    run = engine.start(s, v, kind, user.login, data(v))
    s.flush()
    s.refresh(run)
    return show_run(run)


@app.post("/api/services/{name}/rollback", status_code=202)
def roll_back(name: str, target: Target, user: Developer):
    def data(v):
        to = earlier_version(s, v, target.run).data
        # build_id stays the newest one: otherwise the version we are leaving would be released again
        return {"commit": to["commit"], "digest": to["digest"], "build_id": v.build_id}
    with Session.begin() as s:
        return start_change(s, name, user, "rollback", data)


@app.put("/api/services/{name}/dependencies", status_code=202)
def set_dependencies(name: str, body: Dependencies, user: Developer):
    wanted = sorted(set(body.depends_on))
    with Session.begin() as s:
        known = set(s.scalars(select(Service.name).where(Service.status != "gone"))) - {name}
        if unknown := set(wanted) - known:
            raise HTTPException(422, f"There is no other service named {', '.join(sorted(unknown))}.")
        return start_change(s, name, user, "settings", lambda v: {"depends_on": wanted, "before": {"depends_on": v.depends_on}})


# ---- previews ----
@app.get("/api/previews")
def list_previews(user: Viewer):
    with Session() as s:
        found = s.scalars(select(Preview).join(Service).order_by(Service.name, Preview.number)).all()
        return [{"service": p.service.name, "number": p.number, "title": p.title, "author": p.author, "commit": p.commit,
                 "state": p.state, "message": p.message, "created_at": p.created_at, "ready_at": p.ready_at,
                 "ends_at": p.created_at + timedelta(hours=config.PREVIEW_HOURS) if p.digest else None,
                 "url": config.SERVICE_URL.format(f"{p.service.name}-pr-{p.number}")
                        if p.service.template == "python-api" else None,
                 "pull_request": f"https://github.com/{config.ORG}/{p.service.name}/pull/{p.number}",
                 "may_end": user.may_manage(p.service) and p.state != "ended"} for p in found]


@app.delete("/api/previews/{name}/{number}", status_code=202)
def end_preview(name: str, number: int, user: Developer):
    """Stop the copy now, to free its place. The pull request stays open, and a new commit starts the copy again."""
    with Session.begin() as s:
        v = find(s, name)
        if not user.may_manage(v):
            raise HTTPException(403, f"{name} belongs to {v.owner}. Only its owner or an admin can change it.")
        p = s.get(Preview, (v.id, number), with_for_update=True)
        if p is None:
            raise HTTPException(404, f"{name} has no preview of pull request {number}.")
        p.ended, p.message = p.commit, f"{user.login} ended it. A new commit starts it again."
        s.add(Audit(actor=user.login, action="end preview", service=name, detail={"pull_request": number}))
    return {"ended": True}


# ---- healing ----
@app.put("/api/services/{name}/healing", status_code=202)
def set_healing(name: str, body: Healing, user: Developer):
    with Session.begin() as s:
        return start_change(s, name, user, "settings",
                            lambda v: {"healing": body.level, "before": {"healing": v.protection.get("level")}})


@app.put("/api/services/{name}/tests", status_code=202)
def set_tests(name: str, body: Tests, user: Developer):
    """The switches that break a service on purpose. They need a new pod."""
    with Session.begin() as s:
        return start_change(s, name, user, "settings",
                            lambda v: {"tests": body.on, "before": {"tests": bool(v.protection.get("test_safe"))}})


@app.post("/api/services/{name}/drill", status_code=202)
def test_protection(name: str, body: Drill, user: Developer):
    def data(v):
        fits = {"python-api": ("errors", "latency"), "python-worker": ("stuck",)}[v.template]
        word, _ = health(v, None)
        for bad, why in ((body.fault not in fits, f"This test doesn't fit {name}. Choose from: {', '.join(fits)}."),
                         (not v.protection.get("test_safe"), f"{name} is not safe to test: its test switches are off."),
                         (not v.protection.get("confirmed"), "The healer has not confirmed that it protects this service."),
                         (word != "healthy", f"{name} is not healthy now. Test it when it is.")):
            if bad:
                raise HTTPException(409, why)
        return {"fault": body.fault, "level": v.protection["level"]}
    with Session.begin() as s:
        return start_change(s, name, user, "drill", data)


def level_problem(app, level):
    """Why this app can't have this level, or None."""
    if level in (None, "watch"):
        return None
    if app.namespace in config.OTHER_HEALER:
        return "Self-Heal's own healer repairs this app already. Two would work against each other, so this one may only watch."
    if app.kind != "Rollout":
        return f"It is a {app.kind}. The healer can only change Argo Rollouts, so it may only watch."
    return None


@app.get("/api/apps")
def list_apps(_: Viewer):
    """What else runs in the cluster, and whether it is ready for a healer."""
    with Session() as s:
        return [{"namespace": a.namespace, "name": a.name, "kind": a.kind, "wanted": a.wanted, "level": a.protection["level"],
                 "confirmed": a.protection["confirmed"], "problem": a.protection["problem"], "readiness": a.checks,
                 "only_watch": level_problem(a, "auto")} for a in s.scalars(select(App).order_by(App.namespace, App.name))]


@app.put("/api/apps/{namespace}/{name}/healing", status_code=202)
def enrol_app(namespace: str, name: str, body: Healing, user: Admin):
    """The worker writes the wish into the GitOps repo. The app itself is never changed."""
    with Session.begin() as s:
        a = s.get(App, (namespace, name), with_for_update=True)
        if a is None:
            raise HTTPException(404, f"There is no app named {name} in {namespace}.")
        if why := level_problem(a, body.level):
            raise HTTPException(409, why)
        a.wanted = body.level or "off"
        s.add(Audit(actor=user.login, action="settings", service=f"{namespace}/{name}", detail={"healing": body.level}))
    return {"wanted": body.level or "off"}


def from_healer(ask, *args):
    try:
        return ask(*args)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(404, "This question was answered already, or it has ended.") from exc
        raise HTTPException(503, "The healer gave no useful answer.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(503, "The healer doesn't answer. It may still be repairing: it doesn't need this website.") from exc


@app.get("/api/incidents")
def list_incidents(user: Viewer, service: Annotated[str | None, Query(max_length=63)] = None):
    found = from_healer(healer.incidents, healer.target(service) if service else None)
    with Session() as s:
        live = {healer.target(v.name): v for v in s.scalars(select(Service).where(Service.status != "gone"))}
    for incident in found:
        v = live.get(incident["service"])
        incident["may_answer"] = bool(incident["approval"]) and (user.may_manage(v) if v else user.role == "admin")
    return found


@app.post("/api/approvals/{approval}")
def answer_healer(approval: str, body: Answer, user: Developer):
    incident = next((i for i in list_incidents(user) if (i["approval"] or {}).get("id") == approval), None)
    if incident is None:
        raise HTTPException(404, "This question was answered already, or it has ended.")
    if not incident["may_answer"]:
        raise HTTPException(403, "Only the owner of this service or an admin can answer.")
    result = from_healer(healer.answer, approval, body.approve, user.login)
    with Session.begin() as s:
        s.add(Audit(actor=user.login, action="approve fix" if body.approve else "reject fix",
                    service=incident["service"].split("/")[-1],
                    detail={"incident": incident["id"], "runbook": incident["approval"]["runbook"], "result": result}))
    return {"result": result}


@app.exception_handler(DataError)
def refused_by_postgres(_: Request, exc: DataError):
    """A value that Postgres can't hold, such as a null byte in a name."""
    return JSONResponse({"detail": "The database can't hold one of these values."}, 422)


@app.middleware("http")
async def protect(request: Request, call_next):
    answer = await call_next(request)
    answer.headers["X-Content-Type-Options"] = "nosniff"
    answer.headers["Referrer-Policy"] = "same-origin"
    if not request.url.path.startswith("/api"):
        answer.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'")
    return answer


@app.get("/{path:path}", include_in_schema=False)
def website(path: str):
    """The built website. Its own addresses, like /services/orders, all start from the same page."""
    if path.startswith("api") or "\0" in path:   # no file name can hold a null byte, and asking for one raises
        raise HTTPException(404, "There is no such address.")
    file = (config.WEB / path).resolve()
    if path and file.is_relative_to(config.WEB.resolve()) and file.is_file():
        fixed = path.startswith("assets/")   # their names change with their content
        return FileResponse(file, headers={"Cache-Control": "public, max-age=31536000, immutable" if fixed else "no-cache"})
    if path.startswith("assets/") or not (config.WEB / "index.html").is_file():
        raise HTTPException(404, "There is no such file.")
    return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-cache"})
