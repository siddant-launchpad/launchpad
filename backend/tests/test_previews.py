"""Previews of pull requests: started, limited, ended and always cleaned up."""
import pytest
import yaml
from sqlalchemy import text

from core import config, outside, watching
from core.db import engine as db
from core.errors import Permanent
from tests.pretend import Killed, work
from tests.test_auth import HERE, github, sign_in  # noqa: F401
from tests.test_create import both, client, create, live_service, reset
from worker import main, previews
from worker.previews import watch_previews


def pull(world, number, sha="a" * 40, service="orders", repo=None):
    head = {"sha": sha, "repo": {"full_name": repo or f"{config.ORG}/{service}"}}
    found = {"number": number, "title": f"Change {number}", "user": {"login": "riya"}, "head": head}
    world.pulls.setdefault(service, []).append(found)


def rounds(world, n=2):
    for _ in range(n):
        watch_previews()
    return {(p["service"], p["number"]): p for p in client.get("/api/previews").json()}


def folders(world):
    return {path.split("/")[1] for path in world.content("launchpad-gitops") if path.startswith("previews/")}


def test_a_pull_request_gets_its_own_copy_and_closing_it_removes_everything(world):
    live_service(world)
    before = dict(world.content("launchpad-gitops"))
    pull(world, 7)
    seen = rounds(world)["orders", 7]
    assert (seen["state"], seen["url"]) == ("ready", "http://orders-pr-7.localhost") and seen["ends_at"]
    files = world.content("launchpad-gitops")
    values = yaml.safe_load(files["previews/orders-pr-7/values.yaml"])
    assert values["preview"] == 7 and "healing" not in values
    assert "previews/orders-pr-7/sealed-secret.yaml" in files   # with a Postgres of its own
    world.pulls = {}
    assert rounds(world) == {} and world.content("launchpad-gitops") == before


def test_a_new_commit_replaces_the_copy(world):
    live_service(world)
    pull(world, 7)
    rounds(world)
    secret = world.content("launchpad-gitops")["previews/orders-pr-7/sealed-secret.yaml"]
    world.pulls = {}
    pull(world, 7, "b" * 40)
    assert rounds(world)["orders", 7]["commit"] == "b" * 40
    files = world.content("launchpad-gitops")
    assert files["previews/orders-pr-7/values.yaml"].count("b" * 40) == 1
    assert files["previews/orders-pr-7/sealed-secret.yaml"] == secret   # a new password would lock it out of its own database


def test_never_for_a_fork(world):
    live_service(world)
    pull(world, 8, repo="stranger/orders")
    world.pulls["orders"].append({"number": 9, "title": "x", "user": {"login": "x"}, "head": {"sha": "c" * 40, "repo": None}})
    assert rounds(world) == {} and folders(world) == set()


def test_two_at_most_and_the_next_one_moves_up(world):
    live_service(world)
    create({"name": "emails", "template": "python-worker"})
    work()
    pull(world, 1)
    pull(world, 2, "b" * 40)
    pull(world, 1, "c" * 40, "emails")
    seen = rounds(world, 3)
    assert [seen["orders", 1]["state"], seen["orders", 2]["state"], seen["emails", 1]["state"]] == ["ready", "ready", "waiting"]
    assert "places" in seen["emails", 1]["message"] and folders(world) == {"orders-pr-1", "orders-pr-2"}
    del world.pulls["orders"][0]
    assert rounds(world)["emails", 1]["state"] == "ready" and folders(world) == {"orders-pr-2", "emails-pr-1"}


def test_it_ends_after_a_day_and_a_new_commit_starts_it_again(world):
    live_service(world)
    pull(world, 7)
    rounds(world)
    with db.begin() as c:
        c.execute(text("UPDATE previews SET created_at = now() - interval '25 hours'"))
    seen = rounds(world, 3)["orders", 7]
    assert seen["state"] == "ended" and "24 hours" in seen["message"] and folders(world) == set()
    world.pulls = {}
    pull(world, 7, "b" * 40)
    assert rounds(world)["orders", 7]["state"] == "ready"


def test_ended_by_hand_only_by_who_may(world, github, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, "ROLES", {2: "developer"})
    live_service(world)
    pull(world, 7)
    rounds(world)
    assert sign_in(2).delete("/api/previews/orders/7", headers=HERE).status_code == 403
    assert client.delete("/api/previews/orders/99").status_code == 404
    assert client.delete("/api/previews/orders/7").status_code == 202
    seen = rounds(world)["orders", 7]
    assert seen["state"] == "ended" and "admin ended it" in seen["message"] and folders(world) == set()


def test_no_copy_without_a_good_build_and_our_signature(world, monkeypatch):
    live_service(world)
    pull(world, 7)
    monkeypatch.setattr(outside, "image_digest", lambda *a: None)
    world.build = "failure"
    assert rounds(world)["orders", 7]["state"] == "failed"
    monkeypatch.setattr(outside, "image_digest", lambda name, tag: "sha256:" + "d" * 64)
    asked = []

    def refuse(name, digest, commit, ref):
        asked.append(ref)
        raise Permanent("The image's signature was refused")
    monkeypatch.setattr(outside, "verify_signature", refuse)
    assert "refused" in rounds(world)["orders", 7]["message"]
    assert asked[0] == "refs/pull/7/merge" and folders(world) == set()


def test_an_image_without_a_signature_is_no_failure_while_the_build_runs(world, monkeypatch):
    live_service(world)
    pull(world, 7)
    monkeypatch.setattr(previews.gh, "builds", lambda *a: [{"status": "in_progress", "conclusion": None}])
    assert rounds(world)["orders", 7]["state"] == "building" and folders(world) == set()


def test_deleting_the_service_takes_its_previews_along(world):
    live_service(world)
    pull(world, 7)
    rounds(world)
    client.request("DELETE", "/api/services/orders", json={"confirm": "orders"})
    rounds(world)
    assert folders(world) == set()


@both
@pytest.mark.parametrize("closed", [False, True])
def test_killed_at_every_moment(world, when, closed):
    """Whatever moment it dies at, the next rounds bring it to the same end: one copy, or nothing if it was closed meanwhile."""
    for moment in range(1, 60):
        reset(world)
        live_service(world)
        pull(world, 7)
        world.crossed, world.kill_at = 0, (moment, when)
        try:
            watch_previews()
        except Killed:
            pass
        else:
            break
        finally:
            world.kill_at = None
        if closed:
            world.pulls = {}
        seen = rounds(world, 3)
        assert folders(world) == (set() if closed else {"orders-pr-7"})
        assert closed or seen["orders", 7]["state"] == "ready"
    assert moment > 8


def test_names_that_look_like_a_preview_are_refused(world):
    assert create_status("orders-pr-7") == 422 and create_status("orders-pro") == 202


def create_status(name):
    return client.post("/api/services", json={"name": name, "template": "python-api"}).status_code


@pytest.mark.parametrize("broken", [(watching, "measured"), (main, "watch_supply_chain"), (main, "enrol")])
def test_trouble_elsewhere_does_not_hold_up_the_previews(world, monkeypatch, tmp_path, broken):
    def fails(*_):
        raise RuntimeError("no answer")

    def stop(_):
        raise Killed

    rounds = []
    monkeypatch.setattr(*broken, fails)
    monkeypatch.setattr(previews, "watch_previews", lambda: rounds.append(1))
    monkeypatch.setattr(main, "ALIVE", tmp_path / "alive")
    monkeypatch.setattr(main.signal, "signal", lambda *_: None)
    monkeypatch.setattr(main.time, "sleep", stop)
    with pytest.raises(Killed):
        main.main()
    assert rounds == [1]
