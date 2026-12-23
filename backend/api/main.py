"""The Launchpad API. It only reads and writes the database: the worker holds the GitHub key and does the work."""
import secrets
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import func, select, text

from core import config, names
from core.db import Run, Service, Session
from worker import engine

app = FastAPI(title="Launchpad", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


def signed_in(authorization: Annotated[str, Header()] = "") -> str:
    """shortcut: one shared token, everyone is admin. Phase 3 replaces it with GitHub login and roles."""
    if not config.API_TOKEN or not secrets.compare_digest(authorization.encode(), f"Bearer {config.API_TOKEN}".encode()):
        raise HTTPException(401, "Send the API token: Authorization: Bearer <token>")
    return "admin"


Actor = Annotated[str, Depends(signed_in)]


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
    return {"id": run.id, "kind": run.kind, "status": run.status, "actor": run.actor, "error": run.error,
            "leftovers": run.leftovers, "data": run.data, "created_at": run.created_at, "finished_at": run.finished_at,
            "steps": [{"name": step.name, "status": step.status, "attempts": step.attempts, "message": step.error,
                       "result": step.result, "started_at": step.started_at, "finished_at": step.finished_at}
                      for step in run.steps]}


def show_service(s, v):
    latest = s.scalar(select(Run).where(Run.service_id == v.id).order_by(Run.created_at.desc()).limit(1))
    return {"name": v.name, "template": v.template, "postgres": v.postgres, "valkey": v.valkey, "owner": v.owner,
            "status": v.status, "commit": v.commit, "digest": v.digest, "created_at": v.created_at,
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
        s.execute(select(Service.id).limit(1))
    return {"status": "ready"}


@app.get("/api/services")
def list_services(_: Actor):
    with Session() as s:
        return [show_service(s, v) for v in s.scalars(select(Service).where(Service.status != "gone").order_by(Service.name))]


@app.get("/api/services/{name}")
def get_service(name: str, _: Actor):
    with Session() as s:
        return show_service(s, find(s, name))


@app.get("/api/runs/{run_id}")
def get_run(run_id: str, _: Actor):
    with Session() as s:
        if run := s.get(Run, run_id):
            return show_run(run)
    raise HTTPException(404, "There is no such run.")


@app.post("/api/services", status_code=202)
def create_service(new: NewService, actor: Actor, response: Response):
    """Starts the launch and answers at once. The same request again returns the same run."""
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
def explain_deletion(name: str, _: Actor):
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
def delete_service(name: str, body: Confirmation, actor: Actor):
    if body.confirm != name:
        raise HTTPException(422, f"To delete {name}, type its name exactly.")
    with Session.begin() as s:
        v = find(s, name, lock=True)
        if active := engine.active_run(s, v):
            if active.kind == "delete":
                return show_run(active)
            raise HTTPException(409, f"Wait until the running {active.kind} of {name} has ended.")
        v.status = "deleting"
        run = engine.start(s, v, "delete", actor)
        s.flush()
        s.refresh(run)
        return show_run(run)
