"""Protection levels, test switches, incidents and the protection test."""

import httpx
import pytest
import yaml

from core import healer
from tests.pretend import run_of, work
from tests.test_auth import HERE, github, sign_in  # noqa: F401
from tests.test_change import VALUES, values
from tests.test_create import both, client, kill_everywhere, live_service, reset
from worker.main import watch_health
from worker.steps import with_level


def put(path, **body):
    return client.put(f"/api/services/orders/{path}", json=body)


def show():
    watch_health()
    return client.get("/api/services/orders").json()


def protected(world, level="auto", tests=True):
    live_service(world)
    if tests:
        assert put("tests", on=True).status_code == 202
        work()
    assert put("healing", level=level).status_code == 202
    work()
    assert show()["protection"] | {"level": level, "confirmed": True, "problem": None} == show()["protection"]


def drill(fault="errors"):
    return client.post("/api/services/orders/drill", json={"fault": fault})


# ---- levels ----
def test_on_and_off_are_commits(world):
    live_service(world)
    before = world.content("launchpad-gitops")[VALUES]
    put("healing", level="auto")
    work()
    assert values(world)["healing"] == {"enabled": True, "level": "auto"} and show()["protection"]["confirmed"]
    put("healing", level=None)
    work()
    assert world.content("launchpad-gitops")[VALUES] == before and show()["protection"]["level"] is None


def test_limits_set_by_hand_stay():
    mine = {"healing": {"enabled": True, "level": "auto", "maxReplicas": 2}}
    assert with_level("ask")(mine) == {"healing": {"enabled": True, "level": "ask", "maxReplicas": 2}}
    assert with_level(None)(mine) == {"healing": {"enabled": False, "maxReplicas": 2}}


@pytest.mark.parametrize("level", ["AUTO", "", 1, "auto: x"])
def test_only_known_levels(world, level):
    live_service(world)
    assert put("healing", level=level).status_code == 422


@both
def test_killed_at_every_moment_of_a_switch(world, when):
    def fresh():
        reset(world)
        live_service(world)
        return world, put("healing", level="ask").json()["id"]

    def check(world, run):
        assert run.status == "succeeded", run.error
        assert values(world)["healing"] == {"enabled": True, "level": "ask"}

    kill_everywhere(when, fresh, work, check)


def test_protected_only_when_the_healer_says_so(world, monkeypatch):
    protected(world)
    real = world.healer.ask

    def say(**wrong):
        monkeypatch.setattr(world.healer, "ask", lambda method, path, **more: real(method, path, **more) | wrong)
        return show()["protection"]

    assert say(level="watch")["problem"] == "The healer still sees the level watch."
    assert "no rights" in say(may_change=False)["problem"] and "no rights" in say(may_change=None)["problem"]
    assert "only watches" in say(problem="unknown level 'x'")["problem"]
    assert not say(opted_in=False)["confirmed"]
    monkeypatch.setattr(healer, "ask", lambda *a, **more: (_ for _ in ()).throw(httpx.ConnectError("down")))
    seen = show()
    assert (seen["protection"]["confirmed"], seen["protection"]["problem"]) == (False, "The healer doesn't answer.")
    assert seen["health"] == "healthy"  # the service itself is fine


def test_a_switch_the_healer_never_confirms_is_taken_back(world, monkeypatch):
    live_service(world)
    before = world.content("launchpad-gitops")[VALUES]
    monkeypatch.setattr(
        healer, "protection", lambda name, wanted: {"level": wanted, "confirmed": False, "problem": "It doesn't answer."}
    )
    monkeypatch.setattr("worker.engine.DEFAULT_MINUTES", -1)
    run_id = put("healing", level="auto").json()["id"]
    work()
    assert run_of(run_id).status == "undone" and "doesn't answer" in run_of(run_id).error
    assert world.content("launchpad-gitops")[VALUES] == before


# ---- test switches ----
def test_the_token_joins_the_other_secrets(world):
    live_service(world)  # with a Postgres, so it has a sealed secret already
    put("tests", on=True)
    work()
    sealed = yaml.safe_load(world.content("launchpad-gitops")["services/orders/sealed-secret.yaml"])["spec"]["encryptedData"]
    assert set(sealed) == {"app-password", "postgres-password", "faults-token"} and values(world)["faults"] == {"enabled": True}
    assert show()["protection"]["readiness"]["tests"] is True
    put("tests", on=False)
    work()
    assert "faults" not in values(world) and show()["protection"]["readiness"]["tests"] is False


# ---- the protection test ----
@pytest.mark.parametrize(
    "level, state, words", [("auto", "healed", "It was repaired"), ("watch", "needs_human", "nothing was changed: a reason")]
)
def test_a_drill_ends_well_and_cleans_up(world, level, state, words):
    protected(world, level)
    world.healer.state = state
    run_id = drill().json()["id"]
    assert client.get("/api/services/orders").json()["health"] == "being tested"
    work()
    run = run_of(run_id)
    assert run.status == "succeeded" and words in run.data["outcome"] and world.healer.broken is None


def test_a_drill_without_a_repair_fails_and_cleans_up(world):
    protected(world)
    world.healer.state = "needs_human"
    run_id = drill().json()["id"]
    work()
    assert run_of(run_id).status == "undone" and "did not repair it: a reason" in run_of(run_id).error
    assert world.healer.broken is None and client.get("/api/services/orders").json()["digest"]


@both
def test_killed_at_every_moment_of_a_drill(world, when):
    def fresh():
        reset(world)
        world.healer.__init__(world)
        protected(world)
        return world, drill().json()["id"]

    def check(world, run):
        assert run.status in ("succeeded", "undone") and world.healer.broken is None, run.error

    kill_everywhere(when, fresh, work, check)


def test_no_drill_where_it_is_not_safe(world):
    live_service(world)
    show()
    assert "not safe to test" in drill().json()["detail"]
    put("tests", on=True)
    work()
    show()
    assert "not confirmed" in drill().json()["detail"]
    put("healing", level="auto")
    work()
    show()
    assert "doesn't fit" in drill("stuck").json()["detail"] and drill("crash").status_code == 422
    world.alerts = {
        "svc-orders": [{"name": "ServiceDown", "severity": "critical", "store": None, "since": "x", "summary": "down"}]
    }
    show()
    assert "not healthy" in drill().json()["detail"]


# ---- incidents ----
def asking(world):
    world.healer.stories = [
        {
            "id": "i1",
            "started": 1,
            "alert": "ServiceHighErrorRate",
            "service": "svc-orders/orders",
            "state": "asking",
            "approval": {"id": "a1", "runbook": "restart-service", "expires": 9e9},
            "events": [],
        }
    ]


def test_answering_the_healer(world):
    live_service(world)
    asking(world)
    assert client.get("/api/incidents").json()[0]["may_answer"] is True
    assert client.post("/api/approvals/nope", json={"approve": True}).status_code == 404
    assert client.post("/api/approvals/a1", json={"approve": True}).json() == {"result": "approved"}
    assert world.healer.answers == [("/approvals/a1", {"approve": True, "by": "admin"})]
    assert client.get("/api/activity").json()[0]["action"] == "approve fix"


def test_only_the_owner_or_an_admin_answers(world, github, monkeypatch):  # noqa: F811
    from core import config

    monkeypatch.setattr(config, "ROLES", {2: "developer"})
    live_service(world)
    asking(world)
    for number in (2, 3):
        b = sign_in(number)
        assert b.get("/api/incidents").json()[0]["may_answer"] is False
        assert b.post("/api/approvals/a1", json={"approve": True}, headers=HERE).status_code == 403
    assert world.healer.answers == []


def test_the_healer_is_away(world, monkeypatch):
    monkeypatch.setattr(healer, "ask", lambda *a, **more: (_ for _ in ()).throw(httpx.ConnectError("down")))
    answer = client.get("/api/incidents")
    assert answer.status_code == 503 and "doesn't answer" in answer.json()["detail"]
