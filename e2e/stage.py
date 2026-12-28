"""Launchpad on a stage: the real website, API, worker and database. Only GitHub, the registry, the cluster and the healer are
stand-ins, the same ones as in the backend's tests. Prints nothing secret: the sign-ins exist only in this throwaway database.

    cd backend && .venv/bin/python ../e2e/stage.py     # http://localhost:8020

With NOTICE set it is `make try`: every page says what is simulated, and whoever opens it is signed in.
"""
import os
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.getenv("PORT", "8020"))
sys.path.insert(0, str(ROOT / "backend"))
TRY = bool(os.getenv("NOTICE"))
os.environ |= {"PUBLIC_URL": f"http://localhost:{PORT}", "PYTEST_XDIST_WORKER": "stage"}
if TRY:
    os.environ["SERVICE_URL"] = f"http://localhost:{PORT}/simulated/{{}}"
import tests.conftest  # noqa: E402, F401   first of all: it names the test database

# isort: split
import psycopg  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from core import config, watching  # noqa: E402
from core.db import Base, Login, Session, engine  # noqa: E402
from tests.pretend import World, stand_ins  # noqa: E402

url = engine.url
where = dict(host=url.host, port=url.port, user=url.username, password=url.password, dbname="launchpad")
with psycopg.connect(**where, autocommit=True) as c:
    c.execute(f"DROP DATABASE IF EXISTS {url.database} WITH (FORCE)")
    c.execute(f"CREATE DATABASE {url.database}")
Base.metadata.create_all(engine)

world, patch = World(), pytest.MonkeyPatch()
stand_ins(world, patch)
crossing = world.boundary


def slowly(name, act):
    time.sleep(0.4 if TRY else 0.12)   # the real world takes its time too, so a test can look at a launch while it runs
    return crossing(name, act)


world.boundary = slowly
patch.setattr(watching, "metrics", lambda *_: {"times": [], "charts": [], "goal": {"objective": None, "left": None}})
patch.setattr(watching, "logs", lambda *_: [])
config.ROLES = {1: "admin", 2: "developer"}

from api.auth import digest  # noqa: E402
from api.main import app  # noqa: E402
from worker import main as worker  # noqa: E402

with Session.begin() as s:
    for number, who in ((1, "admin"), (2, "riya"), (3, "guest")):
        s.add(Login(key=digest(f"key-of-{who}"), github_id=number, login=who, expires_at=datetime.now(UTC) + timedelta(hours=8)))


@app.post("/stage/pull-request/{name}/{number}", include_in_schema=False)
def open_pull_request(name: str, number: int):
    head = {"sha": f"{number:040x}", "repo": {"full_name": f"siddant-launchpad/{name}"}}
    world.pulls.setdefault(name, []).append({"number": number, "title": "Try it", "user": {"login": "riya"}, "head": head})


@app.delete("/stage/pull-request/{name}", include_in_schema=False)
def close_pull_requests(name: str):
    world.pulls.pop(name, None)


if TRY:
    config.GITHUB_CLIENT_SECRET = ""   # nobody can sign in with a real account here

    @app.middleware("http")
    async def always_signed_in(request, call_next):
        request.scope["headers"] = [h for h in request.scope["headers"] if h[0] != b"cookie"] + [(b"cookie", b"session=key-of-admin")]
        return await call_next(request)

    @app.get("/simulated/{name}", include_in_schema=False)
    def simulated(name: str):
        return {"service": name, "simulated": "Nothing was deployed. On the real platform, the service itself answers at its own address."}

    # Before the website, which answers every other address
    app.router.routes.insert(0, app.router.routes.pop())

worker.RELEASE_CHECK_SECONDS, worker.HEALTH_CHECK_SECONDS = 1, 1
patch.setattr(worker.signal, "signal", lambda *_: None)   # only the main thread may listen for signals
threading.Thread(target=worker.main, daemon=True).start()
uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=PORT, log_level="warning")
