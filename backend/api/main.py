"""The Launchpad API and the website. They only read and write the database: the worker holds the GitHub key and does the work."""
import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import func, select, text

from api import auth
from api.auth import Developer, Viewer
from core import config, names
from core.db import Audit, Log, Run, Service, Session
from worker import engine

app = FastAPI(title="Launchpad", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.include_router(auth.router)
HEALTH = {"Healthy": "healthy", "Progressing": "recovering", "Paused": "recovering"}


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
    if active:
        return {"create": "launching", "release": "releasing", "delete": "deleting"}[active.kind], None
    if v.phase_at is None or datetime.now(UTC) - v.phase_at > timedelta(minutes=1):
        return "unknown", "The worker hasn't reported for over a minute."
    return HEALTH.get(v.phase, "unhealthy"), v.phase_message


def scorecard(v):
    """Per check: true, false, or null for not checked yet. The pipeline scans before it signs, so its signature proves both."""
    image = v.security if v.digest and v.security.get("digest") == v.digest else {}
    return {"signed": image.get("signed"), "scanned": image.get("signed"),
            "sbom": image["packages"] is not None if image else None, "packages": image.get("packages"),
            **{check: v.security.get(check) for check in ("limits", "probes", "locked")}}


def show_service(s, v, user):
    latest = s.scalar(select(Run).where(Run.service_id == v.id).order_by(Run.created_at.desc()).limit(1))
    word, message = health(v, latest if latest and latest.finished_at is None else None)
    return {"health": word, "health_message": message, "may_manage": user.may_manage(v),
            "name": v.name, "template": v.template, "postgres": v.postgres, "valkey": v.valkey, "owner": v.owner,
            "status": v.status, "commit": v.commit, "digest": v.digest, "created_at": v.created_at,
            "security": scorecard(v),
            "url": f"http://{v.name}.localhost" if v.template == "python-api" else None,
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
    return {"problem": names.problem(name) or (f"There is already a service named {name}." if taken else None)}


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
    stores = " and ".join(label for label, has in (("Postgres", v.postgres), ("Valkey", v.valkey)) if has)
    return {"confirm": name, "will": [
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
    if path.startswith("api"):
        raise HTTPException(404, "There is no such address.")
    file = (config.WEB / path).resolve()
    if path and file.is_relative_to(config.WEB.resolve()) and file.is_file():
        fixed = path.startswith("assets/")   # their names change with their content
        return FileResponse(file, headers={"Cache-Control": "public, max-age=31536000, immutable" if fixed else "no-cache"})
    if path.startswith("assets/") or not (config.WEB / "index.html").is_file():
        raise HTTPException(404, "There is no such file.")
    return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-cache"})
