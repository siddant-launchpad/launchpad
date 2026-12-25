import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from api import auth
from api.main import app
from core import config
from core.db import Login, Service, Session
from tests.test_create import ORDERS, work

HERE = {"Origin": config.PUBLIC_URL}


@pytest.fixture
def github(monkeypatch):
    """GitHub's sign-in: the code is the person's number."""
    def answer(request):
        if request.url.path == "/login/oauth/access_token":
            sent = parse_qs(request.content.decode())
            return httpx.Response(200, json={"access_token": sent["code"][0]} if sent.get("code_verifier") else {"error": "bad"})
        number = int(request.headers["Authorization"].removeprefix("Bearer "))
        return httpx.Response(200, json={"id": number, "login": f"person{number}"})
    monkeypatch.setattr(auth, "http", httpx.Client(transport=httpx.MockTransport(answer)))


def browser():
    return TestClient(app, base_url=config.PUBLIC_URL, follow_redirects=False)


def sign_in(number, target="/"):
    b = browser()
    state = parse_qs(urlparse(b.get("/api/auth/login", params={"next": target}).headers["location"]).query)["state"][0]
    b.landed = b.get("/api/auth/callback", params={"state": state, "code": number})
    return b


def test_sign_in_and_out(world, github):
    b = sign_in(1, "/services/orders")
    assert b.landed.headers["location"] == "/services/orders"
    cookie = next(c for c in b.landed.headers.get_list("set-cookie") if c.startswith("session="))
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert b.get("/api/auth/me").json()["login"] == "person1"
    with Session() as s:   # the database can't open a session
        assert s.scalar(select(Login.key)) != b.cookies["session"]
    old = b.cookies["session"]
    assert b.post("/api/auth/logout", headers=HERE).status_code == 204
    assert browser().get("/api/auth/me", cookies={"session": old}).status_code == 401


def test_a_forged_or_cancelled_sign_in_gets_no_session(world, github):
    b = browser()
    b.get("/api/auth/login")
    assert b.get("/api/auth/callback", params={"state": "guess", "code": 1}).headers["location"] == "/?login=expired"
    assert browser().get("/api/auth/callback", params={"state": "", "code": 1}).headers["location"] == "/?login=expired"
    state = parse_qs(urlparse(b.get("/api/auth/login").headers["location"]).query)["state"][0]
    cancelled = b.get("/api/auth/callback", params={"state": state, "error": "access_denied"})
    assert cancelled.headers["location"] == "/?login=cancelled"
    assert b.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("target", ["https://evil.example", "//evil.example", "/\\evil.example", "evil", "/\n/evil"])
def test_sign_in_never_leads_to_another_site(world, github, target):
    assert sign_in(1, target).landed.headers["location"] == "/"


def test_an_old_session_ends(world, github):
    b = sign_in(1)
    with Session.begin() as s:
        s.execute(update(Login).values(expires_at=func.now() - timedelta(seconds=1)))
    assert b.get("/api/auth/me").status_code == 401


def test_another_site_cannot_use_the_cookie(world, github):
    b = sign_in(1)
    for headers in ({}, {"Origin": "http://orders.localhost"}, {"Origin": "null"}):
        assert b.post("/api/services", json=ORDERS, headers=headers).status_code == 403
        assert b.post("/api/auth/logout", headers=headers).status_code == 403
    assert b.post("/api/services", json=ORDERS, headers=HERE).status_code == 202


def test_roles(world, github):
    admin, owner, other, viewer = (sign_in(number) for number in (1, 2, 3, 99))
    delete = lambda b: b.request("DELETE", "/api/services/orders", json={"confirm": "orders"}, headers=HERE).status_code  # noqa: E731
    assert viewer.get("/api/auth/me").json()["role"] == "viewer"
    assert viewer.post("/api/services", json=ORDERS, headers=HERE).status_code == 403
    assert owner.post("/api/services", json=ORDERS, headers=HERE).status_code == 202
    work()
    assert viewer.get("/api/services/orders").json()["owner"] == "person2"
    may = [b.get("/api/services/orders").json()["may_manage"] for b in (admin, owner, other, viewer)]
    assert may == [True, True, False, False]
    assert (delete(viewer), delete(other), delete(owner)) == (403, 403, 202)
    work()
    owner.post("/api/services", json=ORDERS | {"name": "second"}, headers=HERE)
    work()
    assert admin.request("DELETE", "/api/services/second", json={"confirm": "second"}, headers=HERE).status_code == 202


def test_every_address_needs_a_sign_in(world):
    """Also the ones added later."""
    open_to_all = {"/healthz", "/readyz", "/api/auth/login", "/api/auth/callback", "/{path:path}"}
    routes = {(method, route.path) for route in [*app.routes, *auth.router.routes] if hasattr(route, "dependant")
              for method in route.methods if route.path not in open_to_all}
    assert len(routes) >= 17
    for method, path in routes:
        url = re.sub(r"{\w+}", "orders", path)
        assert browser().request(method, url, headers=HERE).status_code == 401, (method, path)
        assert not any(browser().request(m, url, headers=HERE).is_success for m in ("GET", "POST", "DELETE")), path


def test_no_page_loads_a_script_from_elsewhere():
    """FastAPI's own docs page would, and a script at our address can use the visitor's session."""
    assert not app.docs_url and not app.redoc_url
    assert browser().get("/api/docs").status_code == 404


def test_the_form_can_ask_about_a_name(world):
    from tests.test_create import client
    ask = lambda name: client.get("/api/names", params={"name": name}).json()["problem"]  # noqa: E731
    assert ask("orders") is None and "reserved" in ask("postgres") and "3 to 30" in ask("A")
    client.post("/api/services", json=ORDERS)
    assert "already" in ask("orders")


def test_the_form_refuses_the_name_of_a_deleted_service(world):
    from tests.test_create import client, create
    ask = lambda: client.get("/api/names", params={"name": "orders"}).json()["problem"]  # noqa: E731
    world.build = "failure"
    create()
    work()
    assert ask() is None   # undone, and nothing holds the name
    world.build = "success"
    create()
    work()
    client.request("DELETE", "/api/services/orders", json={"confirm": "orders"})
    work()
    assert client.get("/api/services/orders").status_code == 404
    assert "deleted service" in ask()


def test_the_owner_of_an_old_service_is_not_a_person(world):
    with Session.begin() as s:
        s.add(Service(name="old", template="python-api", postgres=False, valkey=False, owner="admin", status="live"))
    assert not auth.User("person2", "developer").may_manage(Service(owner="admin"))
