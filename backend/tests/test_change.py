"""Changes to a service that is live: rollback and dependencies. And what the monitoring says about it."""
import json
from urllib.parse import parse_qs

import httpx
import pytest
import yaml

from core import watching
from tests.pretend import run_of, work
from tests.test_auth import HERE, github, sign_in  # noqa: F401
from tests.test_create import both, client, create, kill_everywhere, live_service, reset
from worker import engine
from worker.main import find_releases, watch_health

VALUES = "services/orders/values.yaml"


def values(world):
    return yaml.safe_load(world.content("launchpad-gitops")[VALUES])


def two_versions(world):
    """Version one, then version two, which is live. Gives back the run of version one."""
    live_service(world)
    find_releases()
    work()
    second, first = client.get("/api/services/orders/runs").json()
    assert (second["kind"], second["status"], first["kind"]) == ("release", "succeeded", "create")
    return first


def start(first):
    answer = client.post("/api/services/orders/rollback", json={"run": first["id"]})
    assert answer.status_code == 202, answer.text
    return answer.json()["id"]


def assert_rolled_back(world, run):
    assert (run.status, run.service.status) == ("succeeded", "live"), run.error
    assert (run.service.commit, run.service.digest) == (run.data["commit"], run.data["digest"])
    assert values(world)["image"]["digest"] == run.data["digest"]
    find_releases()   # the version we left is the newest build, and must not come back
    assert client.get("/api/services/orders").json()["latest_run"]["kind"] == "rollback"


def test_a_rollback_changes_only_the_digest_and_stays(world):
    first = two_versions(world)
    before = values(world)
    plan = client.get(f"/api/services/orders/rollback/{first['id']}").json()
    assert plan["from"]["digest"] == before["image"]["digest"] and plan["to"]["digest"] == first["data"]["digest"]
    run_id = start(first)
    assert client.get("/api/services/orders").json()["health"] == "rolling back"
    work()
    assert_rolled_back(world, run_of(run_id))
    before["image"]["digest"] = first["data"]["digest"]
    assert values(world) == before


def test_a_push_after_a_rollback_is_released(world):
    start(two_versions(world))
    work()
    world.push("orders", "the fix", {})
    find_releases()
    assert client.get("/api/services/orders").json()["latest_run"]["kind"] == "release"


@both
def test_killed_at_every_moment_of_a_rollback(world, when):
    def fresh():
        reset(world)
        return world, start(two_versions(world))
    kill_everywhere(when, fresh, work, assert_rolled_back)


def test_a_rollback_that_fails_puts_git_back(world):
    first = two_versions(world)
    live = values(world)
    run_id = start(first)
    world.rollout = {"phase": "Degraded", "abort": True, "message": "too many errors"}
    work()
    run = run_of(run_id)
    assert (run.status, run.service.status) == ("undone", "live") and "too many errors" in run.error
    assert values(world) == live and run.service.digest == live["image"]["digest"]


def test_only_a_version_that_was_live_here_can_come_back(world):
    first = two_versions(world)
    ask = lambda run_id: client.post("/api/services/orders/rollback", json={"run": run_id}).status_code  # noqa: E731
    latest = client.get("/api/services/orders").json()["latest_run"]
    assert (ask("nothing"), ask(latest["id"])) == (404, 409)
    assert ask(first["id"]) == 202
    assert ask(first["id"]) == 409   # one at a time


def test_only_the_owner_or_an_admin_may_change_a_service(world, github, monkeypatch):  # noqa: F811
    from core import config
    monkeypatch.setattr(config, "ROLES", {2: "developer"})
    first = two_versions(world)
    for number, reason in ((2, "belongs to"), (3, "")):
        b = sign_in(number)
        for method, path, body in (("POST", "rollback", {"run": first["id"]}), ("PUT", "dependencies", {"depends_on": []})):
            answer = b.request(method, f"/api/services/orders/{path}", json=body, headers=HERE)
            assert answer.status_code == 403 and reason in answer.json()["detail"]


def depend(*names):
    return client.put("/api/services/orders/dependencies", json={"depends_on": names})


def two_services(world):
    live_service(world)
    create({"name": "null", "template": "python-api"})   # a name that YAML would read as "nothing"
    work()


def test_dependencies_are_a_commit_and_come_back_from_the_cluster(world):
    two_services(world)
    before = world.content("launchpad-gitops")[VALUES]
    assert depend("payments").status_code == depend("orders").status_code == 422
    assert depend("null", "null").status_code == 202
    work()
    watch_health()
    assert values(world)["dependsOn"] == client.get("/api/services/orders").json()["depends_on"] == ["null"]
    assert "services that need it: orders." in client.get("/api/services/null/deletion").json()["will"][0]
    depend()
    work()
    assert world.content("launchpad-gitops")[VALUES] == before
    assert client.get("/api/services/orders").json()["digest"]   # not a new version, so the live one stays known


@both
def test_killed_at_every_moment_of_a_settings_change(world, when):
    def fresh():
        reset(world)
        two_services(world)
        return world, depend("null").json()["id"]

    def check(world, run):
        assert (run.status, run.service.status) == ("succeeded", "live"), run.error
        assert values(world)["dependsOn"] == ["null"]
        assert world.log.count("commit launchpad-gitops") == 3
    kill_everywhere(when, fresh, work, check)


def test_settings_that_never_arrive_are_put_back(world, monkeypatch):
    two_services(world)
    before = world.content("launchpad-gitops")[VALUES]
    monkeypatch.setattr(engine, "DEFAULT_MINUTES", -1)
    monkeypatch.setattr("worker.steps.depends_on", lambda rollout: ["old"])
    run_id = depend("null").json()["id"]
    work()
    assert run_of(run_id).status == "undone"
    assert world.content("launchpad-gitops")[VALUES] == before


def test_a_file_edited_by_hand_is_not_broken(world):
    two_services(world)
    world.push("launchpad-gitops", "by hand", {VALUES: world.content("launchpad-gitops")[VALUES] + "dependsOn:\n  - old\n"})
    before = world.content("launchpad-gitops")[VALUES]
    run_id = depend("null").json()["id"]
    work()
    assert "edited by hand" in run_of(run_id).error and world.content("launchpad-gitops")[VALUES] == before


# ---- monitoring ----
FIRING = {"name": "ServiceHighErrorRate", "severity": "critical", "since": "2026-12-24T10:00:00Z",
          "summary": "orders: 50% of requests fail"}


def test_an_alert_shows_in_the_health(world):
    create()
    work()
    show = lambda: (watch_health(), client.get("/api/services/orders").json())[1]  # noqa: E731
    world.alerts = {"svc-orders": [FIRING | {"name": "ServiceErrorBudgetBurn"}]}
    v = show()
    assert v["health"] == "healthy" and len(v["alerts"]) == 1   # that one is about the last hours
    world.alerts["svc-orders"].append(FIRING)
    v = show()
    assert (v["health"], v["health_message"]) == ("alerting", FIRING["summary"])
    world.alerts = {}
    assert show()["health"] == "healthy"


def test_no_answer_about_alerts_is_not_good_news(world, monkeypatch):
    create()
    work()
    monkeypatch.setattr(watching, "alerts", lambda: 1 / 0)
    watch_health()
    v = client.get("/api/services/orders").json()
    assert (v["health"], v["alerts"]) == ("unknown", None)


@pytest.fixture
def monitoring(monkeypatch):
    """A pretend Prometheus and Loki. Keeps what they were asked."""
    asked = []

    def answer(request):
        asked.append(parse_qs(request.url.query.decode()) | {"path": request.url.path})
        if request.url.path.startswith("/loki"):
            rows = [["2000000000", '{"ts": "x", "level": "ERROR", "service": "orders", "msg": "no", "status": 500}\n'],
                    ["1000000000", "Traceback\n"]]
            return httpx.Response(200, json={"data": {"result": [{"stream": {"pod": "orders-1"}, "values": rows}]}})
        if request.url.path.endswith("query_range"):
            start = int(asked[-1]["start"][0])
            return httpx.Response(200, json={"data": {"result": [{"values": [[start, "NaN"], [start + 30, "1.5"]]}]}})
        return httpx.Response(200, json={"data": {"result": []}})
    real = httpx.Client(transport=httpx.MockTransport(answer))
    monkeypatch.setattr(watching.httpx, "get", lambda url, params, timeout: real.get(url, params=params))
    return asked


def test_metrics_are_only_about_this_service(world, monitoring):
    create()
    m = client.get("/api/services/orders/metrics").json()
    assert m["charts"][0]["values"][:3] == [None, 1.5, None] and len(m["times"]) == len(m["charts"][0]["values"])
    assert m["goal"] == {"objective": None, "left": None}
    queries = [q["query"][0] for q in monitoring if q["query"][0] not in ("vector(0.05)", "vector(1)")]
    assert queries and all('"svc-orders"' in q for q in queries)
    assert client.get("/api/services/orders/metrics?hours=999").status_code == 422
    assert client.get("/api/services/payments/metrics").status_code == 404


def test_a_search_text_never_becomes_a_query(world, monitoring):
    create()
    text = '"} or {namespace="demo"} |= "\\'
    lines = client.get("/api/services/orders/logs", params={"search": text}).json()
    assert monitoring[0]["query"] == ['{namespace="svc-orders",app="orders"} |= ' + json.dumps(text)]
    assert [(x["level"], x["message"], x["more"]) for x in lines] == [("ERROR", "no", {"status": 500}), (None, "Traceback", {})]


def test_without_monitoring_the_page_says_so(world, monkeypatch):
    create()
    monkeypatch.setattr(watching.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("no")))
    for page in ("metrics", "logs"):
        answer = client.get(f"/api/services/orders/{page}")
        assert answer.status_code == 503 and "monitoring doesn't answer" in answer.json()["detail"]


def test_an_alert_with_two_severities_shows_once(monkeypatch):
    def alert(severity, state="firing"):
        return {"labels": {"alertname": "ServiceErrorBudgetBurn", "namespace": "svc-orders", "severity": severity},
                "state": state, "activeAt": "2026-12-24T00:00:00Z", "annotations": {}}
    monkeypatch.setattr(watching, "ask", lambda *_: {"alerts": [alert("warning"), alert("critical")]})
    assert [a["severity"] for a in watching.alerts()["svc-orders"]] == ["critical"]
    monkeypatch.setattr(watching, "ask", lambda *_: {"alerts": [alert("warning"), alert("critical", "pending")]})
    assert [a["severity"] for a in watching.alerts()["svc-orders"]] == ["warning"]


@pytest.mark.parametrize("text", ['{"level": 30, "msg": {"a": 1}}', '{"level": null, "msg": null}', '[1]', '"x"', "7", "{", ""])
def test_any_log_line_becomes_text(text):
    shown = watching.line(1, "pod", text)
    assert isinstance(shown["message"], str) and isinstance(shown["level"], str | None)
