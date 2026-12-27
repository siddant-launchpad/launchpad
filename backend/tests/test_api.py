import pytest
from fastapi.testclient import TestClient

from api.main import app
from tests.test_create import ORDERS, client


@pytest.mark.parametrize("name", ["", "ab", "Orders", "orders-", "-orders", "1orders", "a--b", "a" * 31, "orders\n",
                                  "../etc", "a;rm -rf", "postgres", "launchpad", "ordérs"])
def test_bad_names_are_refused(world, name):
    answer = client.post("/api/services", json=ORDERS | {"name": name})
    assert answer.status_code == 422 and answer.json()["detail"][0]["loc"] == ["body", "name"]


def test_other_bad_input_is_refused(world):
    assert client.post("/api/services", json=ORDERS | {"template": "../shared"}).status_code == 422
    assert client.post("/api/services", json=ORDERS | {"replicas": 100}).status_code == 422


def test_nothing_works_without_the_token(world):
    stranger = TestClient(app)
    for method, path in [("GET", "/api/services"), ("POST", "/api/services"), ("DELETE", "/api/services/orders")]:
        assert stranger.request(method, path, json=ORDERS).status_code == 401
        assert stranger.request(method, path, json=ORDERS, headers={"Authorization": "Bearer "}).status_code == 401


def test_a_different_request_for_a_taken_name_is_a_clash(world):
    assert client.post("/api/services", json=ORDERS).status_code == 202
    assert client.post("/api/services", json=ORDERS | {"postgres": False}).status_code == 409


def test_the_limit_holds_under_parallel_requests(world):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda i: client.post("/api/services", json=ORDERS | {"name": f"svc{i}"}).status_code, range(6)))
    assert sorted(codes) == [202] * 3 + [409] * 3


def test_no_delete_while_a_create_is_running(world):
    client.post("/api/services", json=ORDERS)
    assert client.request("DELETE", "/api/services/orders", json={"confirm": "orders"}).status_code == 409


def test_a_worker_always_gets_its_queue(world):
    client.post("/api/services", json={"name": "mailer", "template": "python-worker"})
    assert client.get("/api/services/mailer").json()["valkey"] is True


def test_a_null_byte_is_the_callers_mistake(world):
    # Postgres stores none and refuses the question. That was a 500.
    for path in ("/api/services/%00", "/api/services/a%00b/runs", "/api/runs/%00", "/api/names?name=%00"):
        assert client.get(path).status_code == 422, path
