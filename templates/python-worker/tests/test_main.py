"""The worker against a small in-memory stand-in for Valkey."""
import json

import pytest
import redis
from fastapi.testclient import TestClient

import main


class FakeQueue:
    """Lists, with the left end first, like Valkey."""

    def __init__(self):
        self.lists = {"jobs": [], "processing": [], "failed": []}

    def ping(self): return True
    def llen(self, name): return len(self.lists[name])
    def lpush(self, name, value): self.lists[name].insert(0, value)
    def lrem(self, name, _count, value): self.lists[name].remove(value)

    def lmove(self, first, second, src, dest):
        if not self.lists[first]:
            return None
        value = self.lists[first].pop(0 if src == "LEFT" else -1)
        self.lists[second].insert(0 if dest == "LEFT" else len(self.lists[second]), value)
        return value

    def blmove(self, first, second, timeout, src, dest):
        value = self.lmove(first, second, src, dest)
        if value is None:
            main.stopping.set()   # nothing left to do: end the loop
        return value

    def pipeline(self, transaction): return self
    def __enter__(self): return self
    def __exit__(self, *_): return False
    def execute(self): pass


@pytest.fixture
def queue(monkeypatch):
    fake = FakeQueue()
    monkeypatch.setattr(main, "queue", fake)
    main.stopping.clear()
    return fake


def test_a_job_is_accepted_and_done(queue, monkeypatch):
    seen = []
    monkeypatch.setattr(main, "handle", seen.append)
    assert TestClient(main.app).post("/jobs", json={"order": 1}).status_code == 202   # no lifespan: loop runs below
    main.work()
    assert seen == [{"order": 1}] and not any(queue.lists.values())


def test_a_failing_job_is_tried_three_times_then_set_aside(queue, monkeypatch):
    tries = []

    def broken(data):
        tries.append(data)
        raise ValueError("boom")
    monkeypatch.setattr(main, "handle", broken)
    TestClient(main.app).post("/jobs", json={})
    main.work()
    assert len(tries) == 3
    assert [len(queue.lists[n]) for n in ("jobs", "processing", "failed")] == [0, 0, 1]


def test_jobs_left_by_a_dead_pod_run_first(queue, monkeypatch):
    seen = []
    monkeypatch.setattr(main, "handle", lambda data: seen.append(data["n"]))
    job = lambda n: json.dumps({"id": str(n), "attempt": 1, "data": {"n": n}})  # noqa: E731
    queue.lists["processing"], queue.lists["jobs"] = [job(1)], [job(2)]
    main.work()
    assert seen == [1, 2]


@pytest.mark.parametrize("bad", [b"not json", b"42", b'{"order": 1}', b'{"id": "1", "attempt": "x", "data": {}}'])
def test_a_job_that_cannot_be_read_is_set_aside(queue, monkeypatch, bad):
    # The exception ended the thread. After a restart the same job came first again.
    seen = []
    monkeypatch.setattr(main, "handle", seen.append)
    queue.lists["jobs"] = [json.dumps({"id": "2", "attempt": 1, "data": {"n": 2}}), bad]   # the right end goes first
    main.work()
    assert seen == [{"n": 2}] and queue.lists == {"jobs": [], "processing": [], "failed": [bad]}


def test_valkey_down_is_a_503(monkeypatch):
    def down(*_):
        raise redis.ConnectionError
    monkeypatch.setattr(main.queue, "lpush", down)
    assert TestClient(main.app).post("/jobs", json={}).status_code == 503
