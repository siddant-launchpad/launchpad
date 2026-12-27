import httpx
import pytest
from fastapi.testclient import TestClient

from api.main import app
from core import config, outside
from core.db import Session, Step
from core.errors import Permanent
from tests.pretend import Killed, run_of, work
from worker import engine
from worker.main import find_releases

client = TestClient(app, headers={"Authorization": "Bearer test-token"})
ORDERS = {"name": "orders", "template": "python-api", "postgres": True}


both = pytest.mark.parametrize("when", ["before", "after"])


def create(body=ORDERS):
    answer = client.post("/api/services", json=body)
    assert answer.status_code == 202, answer.text
    return answer.json()["id"]


def folder(world, name="orders"):
    return {f for f in world.content("launchpad-gitops") if f.startswith(f"services/{name}/")}


def assert_live_once(world, run):
    assert (run.status, run.service.status) == ("succeeded", "live"), run.error
    assert world.log.count("made orders") == 1
    assert world.log.count("commit orders") == 1            # the starter code
    assert world.log.count("commit launchpad-gitops") == 1  # one GitOps commit, so the passwords were made once
    assert folder(world) == {"services/orders/values.yaml", "services/orders/sealed-secret.yaml"}
    assert run.service.digest in world.content("launchpad-gitops")["services/orders/values.yaml"]
    assert "main.py" in world.content("orders") and "__SERVICE__" not in world.content("orders")["main.py"]


def assert_nothing_left(world, run):
    assert (run.status, run.service.status, run.leftovers) == ("undone", "gone", []), run.leftovers
    assert not folder(world)
    assert "orders" not in world.repos or world.repos["orders"]["archived"]


def kill_everywhere(when, world_maker, scenario, check):
    """Repeat the scenario, each time killing the worker at the next call to the outside, until every call had its turn."""
    for moment in range(1, 1000):
        world, run_id = world_maker()
        world.crossed, world.kill_at = 0, (moment, when)
        try:
            scenario()
        except Killed:
            world.kill_at = None
            scenario()
            check(world, run_of(run_id))
        else:
            assert world.crossed == moment - 1 > 5
            print(f"\nkilled {when} each of {world.crossed} outside calls")
            return


def reset(world, **settings):
    from sqlalchemy import text

    from core.db import engine as db
    with db.begin() as c:
        c.execute(text("TRUNCATE services, runs, steps, logs, logins, audit RESTART IDENTITY CASCADE"))
    world.__init__()   # the same object, because the pretend GitHub is wired to it
    for name, value in settings.items():
        setattr(world, name, value)


def test_from_nothing_to_live(world):
    run_id = create()
    work()
    assert_live_once(world, run_of(run_id))


def test_a_second_cluster_has_its_own_branch_and_addresses(world, monkeypatch):
    """The pretend GitHub refuses every read and write on another branch of the GitOps repo."""
    monkeypatch.setattr(config, "GITOPS_BRANCH", "aws")
    monkeypatch.setattr(config, "SERVICE_URL", "https://services.test/{}")
    monkeypatch.setattr(config, "PUBLIC_URL", "https://launchpad.test")
    run_id = create()
    work()
    assert_live_once(world, run_of(run_id))
    assert client.get("/api/services/orders").json()["url"] == "https://services.test/orders"
    comment = world.content("orders")[".github/workflows/build.yml"]
    assert "https://launchpad.test/previews" in comment and "https://services.test/$SERVICE-pr-$PR\n" in comment
    assert client.get("/api/auth/me").json()["service_url"] == "https://services.test/{}"
    assert client.request("DELETE", "/api/services/orders", json={"confirm": "orders"}).status_code == 202
    work()
    assert not folder(world)


@both
def test_killed_at_every_moment_of_a_create(world, when):
    def fresh():
        reset(world)
        return world, create()
    kill_everywhere(when, fresh, work, assert_live_once)


@both
@pytest.mark.parametrize("breaks", [{"build": "failure"}, {"rollout": {"phase": "Degraded"}}], ids=["build", "healthy"])
def test_killed_at_every_moment_of_an_undo(world, monkeypatch, breaks, when):
    monkeypatch.setitem(engine.MINUTES, "healthy", -1)   # no patience: Degraded fails at once

    def fresh():
        reset(world, **breaks)
        return world, create()
    kill_everywhere(when, fresh, work, assert_nothing_left)


def test_two_identical_requests_make_one_service(world):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: client.post("/api/services", json=ORDERS), range(8)))
    assert sorted(a.status_code for a in answers) == [200] * 7 + [202]
    assert len({a.json()["id"] for a in answers}) == 1
    work()
    assert_live_once(world, run_of(answers[0].json()["id"]))


def test_a_repo_that_existed_before_is_never_touched(world):
    world.make_repo("orders", "someone's work")
    before = dict(world.repos["orders"])
    run_id = create()
    work()
    run = run_of(run_id)
    assert (run.status, run.service.status) == ("undone", "gone") and "already exists" in run.error
    assert world.repos["orders"] == before


def test_a_repo_that_appears_between_check_and_create_is_not_touched(world):
    run_id = create()
    engine.tick()   # check
    world.make_repo("orders", "someone's work")
    before = dict(world.repos["orders"])
    work()
    assert "appeared meanwhile" in run_of(run_id).error and world.repos["orders"] == before


def test_undo_archives_a_repo_somebody_already_pushed_to(world):
    world.build = "failure"
    run_id = create()
    for _ in range(3):   # check, repo, code
        engine.tick()
    world.push("orders", "my first change", {"main.py": "mine"})
    work()
    assert run_of(run_id).status == "undone" and world.repos["orders"]["archived"]


def test_waits_until_github_gives_access_to_the_new_repo(world):
    run_id = create()
    engine.tick()   # check
    real, world.unreachable = world.unreachable, {"orders"}
    engine.tick()
    assert "Waiting for GitHub to give" in run_of(run_id).steps[1].error
    world.unreachable = real
    work()
    assert_live_once(world, run_of(run_id))


def test_undo_says_what_is_left_without_the_admin_permission(world):
    world.build, world.admin_allowed = "failure", False
    run_id = create()
    work()
    run = run_of(run_id)
    assert (run.status, run.service.status) == ("failed", "gone")
    assert "by hand" in run.leftovers[0]["message"] and "orders" in world.repos


def test_a_refused_signature_never_reaches_gitops(world, monkeypatch):
    def refuse(*_):
        raise Permanent("The image's signature was refused")
    monkeypatch.setattr(outside, "verify_signature", refuse)
    run_id = create()
    work()
    assert "signature" in run_of(run_id).error and world.log.count("commit launchpad-gitops") == 0


def test_no_network_is_retried_and_gives_up_in_the_end(world):
    run_id = create()
    world.offline = True
    for _ in range(5):
        with Session.begin() as s:
            s.get(engine.Run, run_id).run_after = engine.func.now()
        engine.tick()
    with Session.begin() as s:
        step = s.get(Step, (run_id, 0))
        assert (step.status, step.errors) == ("running", 5)
        step.spent = 100_000
    work()
    assert run_of(run_id).status == "undone" and "Gave up after 10 minutes" in run_of(run_id).error


def test_time_while_launchpad_was_off_does_not_count(world):
    run_id = create()
    engine.begin(run_id, 0)
    with Session.begin() as s:
        s.get(Step, (run_id, 0)).touched_at -= engine.timedelta(hours=9)
    engine.begin(run_id, 0)
    assert run_of(run_id).steps[0].spent == 60


# ---- releases ----
def live_service(world):
    create()
    work()
    return world.push("orders", "a change", {"main.py": "new"})


def test_a_new_build_is_released_once(world):
    commit = live_service(world)
    find_releases()
    find_releases()   # already running: no second one
    work()
    find_releases()   # already live: no third one
    assert not engine.tick()
    service = client.get("/api/services/orders").json()
    assert service["commit"] == commit and service["latest_run"]["status"] == "succeeded"
    assert service["digest"] in world.content("launchpad-gitops")["services/orders/values.yaml"]


def test_a_failed_build_on_main_is_shown_until_it_is_fixed(world, monkeypatch):
    commit = live_service(world)
    before = client.get("/api/services/orders").json()
    world.build = "failure"
    find_releases()
    service = client.get("/api/services/orders").json()
    assert service["failed_build"] == {"commit": commit, "url": "https://build", "ended_with": "failure"}
    assert service["digest"] == before["digest"] and service["latest_run"]["kind"] == "create"   # nothing was released
    with monkeypatch.context() as m:   # somebody runs it again: until it ends, the failure is the last thing known
        m.setattr("worker.main.gh.builds", lambda name, query: [] if "success" in query else [{"status": "in_progress"}])
        find_releases()
    assert client.get("/api/services/orders").json()["failed_build"]["commit"] == commit
    world.build = "success"
    find_releases()
    service = client.get("/api/services/orders").json()
    assert service["failed_build"] is None and service["latest_run"]["kind"] == "release"
    work()
    world.build = "failure"   # the build of what is live, run once more: nothing is missing
    find_releases()
    assert client.get("/api/services/orders").json()["failed_build"] is None


def test_trouble_with_one_repo_does_not_hold_up_the_others(world, monkeypatch):
    create(ORDERS | {"name": "aaa"})
    live_service(world)
    real = world.answer

    def broken(request):
        return httpx.Response(403, json={"message": "blocked"}) if "/aaa/actions" in request.url.path else real(request)
    monkeypatch.setattr(world, "answer", broken)
    find_releases()
    assert client.get("/api/services/orders").json()["latest_run"]["kind"] == "release"


@both
def test_killed_at_every_moment_of_a_stopped_release(world, when):
    """The canary stops the new version: Git must go back to the old one, and the build isn't tried again."""
    good = {}

    def fresh():
        reset(world)
        live_service(world)
        good["digest"] = client.get("/api/services/orders").json()["digest"]
        world.rollout = {"phase": "Degraded", "abort": True, "message": "RolloutAborted"}
        find_releases()
        return world, client.get("/api/services/orders").json()["latest_run"]["id"]

    def check(world, run):
        assert (run.kind, run.status, run.service.status) == ("release", "undone", "live")
        assert good["digest"] in world.content("launchpad-gitops")["services/orders/values.yaml"]
        assert run.service.digest == good["digest"]
        find_releases()
        assert not engine.tick()
    kill_everywhere(when, fresh, work, check)


# ---- delete ----
def test_delete_needs_the_exact_name(world):
    create()
    work()
    assert client.request("DELETE", "/api/services/orders", json={"confirm": "Orders"}).status_code == 422
    assert "Permanently delete the data in its Postgres" in " ".join(client.get("/api/services/orders/deletion").json()["will"])


@both
def test_killed_at_every_moment_of_a_delete(world, when):
    def fresh():
        reset(world)
        create()
        work()
        return world, client.request("DELETE", "/api/services/orders", json={"confirm": "orders"}).json()["id"]

    def check(world, run):
        assert (run.status, run.service.status, run.leftovers) == ("succeeded", "gone", [])
        assert not folder(world) and world.repos["orders"]["archived"]
    kill_everywhere(when, fresh, work, check)


def test_a_stuck_delete_can_be_repeated(world, monkeypatch):
    create()
    work()
    monkeypatch.setattr(engine, "CLEANUP_MINUTES", -1)
    monkeypatch.setattr(outside, "cluster", lambda path: {})   # the namespace never goes away
    client.request("DELETE", "/api/services/orders", json={"confirm": "orders"})
    work()
    assert client.get("/api/services/orders").json()["status"] == "stuck"
    monkeypatch.setattr(outside, "cluster", lambda path: None)
    assert client.request("DELETE", "/api/services/orders", json={"confirm": "orders"}).status_code == 202
    work()
    assert client.get("/api/services/orders").status_code == 404
