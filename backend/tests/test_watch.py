"""What the website shows: build parts, logs, health, history and the live stream."""
import json
import time
from datetime import timedelta

import pytest
from sqlalchemy import func, update

from core import config
from core.db import Run, Service, Session
from tests.pretend import work
from tests.test_create import client, create, live_service
from worker.main import find_releases, watch_health


def test_the_build_shows_its_parts_and_logs(world):
    run_id = create()
    work()
    run = client.get(f"/api/runs/{run_id}").json()
    assert [(p["name"], p["status"]) for p in run["parts"]] == [(n, "done") for n in ("Test", "Build", "Scan", "Push", "Sign")]
    assert client.get(f"/api/runs/{run_id}/log/test").text == "1 passed\n"   # no colour codes, no times
    assert client.get(f"/api/runs/{run_id}/log/nothing").status_code == 404


def test_a_failed_test_keeps_its_log_after_the_repo_is_gone(world):
    world.build = "failure"
    run_id = create()
    work()
    run = client.get(f"/api/runs/{run_id}").json()
    assert "orders" not in world.repos
    assert [p["status"] for p in run["parts"]] == ["failed"] + ["skipped"] * 4
    assert client.get(f"/api/runs/{run_id}/log/test").text == "1 passed\n"


def test_trouble_with_the_parts_never_stops_a_launch(world, monkeypatch):
    monkeypatch.setattr("worker.steps.build_parts", lambda job: 1 / 0)
    run_id = create()
    work()
    assert client.get(f"/api/runs/{run_id}").json()["status"] == "succeeded"


def test_a_step_that_works_at_once_still_shows_how_long_it_took(world, monkeypatch):
    monkeypatch.setattr("core.outside.verify_signature", lambda *a: time.sleep(0.3))
    run_id = create()
    work()
    with Session() as s:
        step = next(step for step in s.get(Run, run_id).steps if step.name == "image")
        assert (step.finished_at - step.started_at).total_seconds() >= 0.3


@pytest.mark.parametrize("phase, word", [("Healthy", "healthy"), ("Progressing", "recovering"), ("Degraded", "unhealthy")])
def test_health_comes_from_the_cluster(world, phase, word):
    create()
    assert client.get("/api/services/orders").json()["health"] == "launching"
    work()
    world.rollout = {"phase": phase, "message": "why"}
    watch_health()
    v = client.get("/api/services/orders").json()
    assert (v["health"], v["health_message"]) == (word, "why")


def test_old_health_is_not_shown_as_current(world):
    create()
    work()
    watch_health()
    with Session.begin() as s:
        s.execute(update(Service).values(phase_at=func.now() - timedelta(minutes=2)))
    assert client.get("/api/services/orders").json()["health"] == "unknown"
    world.offline = True
    watch_health()   # no answer from the cluster changes nothing
    assert client.get("/api/services/orders").json()["health"] == "unknown"


def test_history_and_activity(world):
    live_service(world)
    find_releases()
    work()
    assert [run["kind"] for run in client.get("/api/services/orders/runs").json()] == ["release", "create"]
    actions = [a["action"] for a in client.get("/api/activity").json()]
    assert actions == ["release succeeded", "release", "create succeeded", "create"]


def test_the_stream_ends_with_the_run(world):
    run_id = create()
    work()
    answer = client.get(f"/api/runs/{run_id}/events")
    assert answer.headers["content-type"].startswith("text/event-stream")
    assert json.loads(answer.text.removeprefix("data: "))["status"] == "succeeded"
    assert client.get("/api/runs/nothing/events").status_code == 404


def test_the_website_is_served_and_nothing_else(tmp_path, monkeypatch):
    (tmp_path / "dist/assets").mkdir(parents=True)
    (tmp_path / "dist/index.html").write_text("the page")
    (tmp_path / "dist/assets/a.js").write_text("code")
    (tmp_path / "secret").write_text("secret")
    monkeypatch.setattr(config, "WEB", tmp_path / "dist")
    assert client.get("/services/orders").text == "the page"
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]
    assert client.get("/assets/a.js").text == "code"
    assert client.get("/assets/old.js").status_code == client.get("/api/nothing").status_code == 404
    for path in ("/../secret", "/%2e%2e/secret", "/assets/..%2f..%2fsecret", "//etc/passwd"):
        assert "secret" not in client.get(path).text and "root:" not in client.get(path).text


def test_a_slow_first_start_is_explained_and_waited_for(world, monkeypatch):
    real = world.cluster

    def slow(path):
        found = real(path)
        if found and "rollouts" in path:
            found["status"] |= {"phase": "Degraded", "message": "ProgressDeadlineExceeded: ReplicaSet has timed out."}
        return found
    monkeypatch.setattr("core.outside.cluster", slow)
    run_id = create()
    with pytest.raises(AssertionError, match="never ended"):
        work(limit=60)
    with Session() as s:
        run = s.get(Run, run_id)
        step = next(step for step in run.steps if step.name == "healthy")
        assert run.status == "running" and "may still be downloading" in step.error
