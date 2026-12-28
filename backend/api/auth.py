"""Who is asking, and what may they do.

People sign in with GitHub. Their GitHub token is used once, to learn who they are, and is never stored.
The browser gets a random session key in a cookie that scripts can't read; the database keeps only its hash.
"""
import base64
import hashlib
import json
import secrets
from datetime import timedelta
from typing import Annotated, NamedTuple
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import delete, func, select

from core import config
from core.db import Login, Session

router = APIRouter(prefix="/api/auth")
http = httpx.Client(timeout=20, headers={"Accept": "application/json"})
SECURE = config.PUBLIC_URL.startswith("https://")
LEVELS = {"viewer": 0, "developer": 1, "admin": 2}


class User(NamedTuple):
    login: str
    role: str

    def may_manage(self, service):
        return self.role == "admin" or (self.role == "developer" and self.login == service.owner)


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def signed_in(request: Request) -> User:
    header = request.headers.get("authorization", "")
    if header:   # scripts, such as tests/live_kill.py
        if config.API_TOKEN and secrets.compare_digest(header.encode(), f"Bearer {config.API_TOKEN}".encode()):
            return User("admin", "admin")
        raise HTTPException(401, "The API token is wrong.")
    with Session() as s:
        login = s.scalar(select(Login).where(Login.key == digest(request.cookies.get("session", "")),
                                             Login.expires_at > func.now()))
    if login is None:
        raise HTTPException(401, "Sign in first.")
    # A browser sends the cookie by itself, so a change must also prove that it comes from our own page
    if request.method not in ("GET", "HEAD") and request.headers.get("origin") != config.PUBLIC_URL:
        raise HTTPException(403, "This request didn't come from the Launchpad website.")
    return User(login.login, config.ROLES.get(login.github_id, "viewer"))   # looked up each time: a lost role counts at once


def at_least(role):
    def check(user: Annotated[User, Depends(signed_in)]) -> User:
        if LEVELS[user.role] < LEVELS[role]:
            raise HTTPException(403, f"This needs the role {role}. You are signed in as {user.login} ({user.role}).")
        return user
    return Depends(check)


Viewer, Developer, Admin = (Annotated[User, at_least(role)] for role in ("viewer", "developer", "admin"))


def safe(path):
    """Only a path on our own site, so a link can't use our sign-in to send people elsewhere."""
    return path if path.startswith("/") and path[1:2] not in ("/", "\\") and path.isprintable() else "/"


@router.get("/login")
def login(next: str = "/"):
    if not config.GITHUB_CLIENT_SECRET:
        return RedirectResponse("/?login=not-set-up", 303)
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    answer = RedirectResponse("https://github.com/login/oauth/authorize?" + urlencode({
        "client_id": config.GITHUB_CLIENT_ID, "redirect_uri": f"{config.PUBLIC_URL}/api/auth/callback",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}), 303)
    note = base64.urlsafe_b64encode(json.dumps([state, verifier, safe(next)]).encode()).decode()
    answer.set_cookie("login", note, max_age=600, path="/api/auth", httponly=True, samesite="lax", secure=SECURE)
    return answer


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = ""):
    try:
        expected, verifier, target = json.loads(base64.urlsafe_b64decode(request.cookies.get("login", "")))
    except ValueError:
        expected, verifier, target = "", "", "/"
    if not expected or not secrets.compare_digest(state.encode(), expected.encode()):
        answer = RedirectResponse("/?login=expired", 303)
    elif not code:   # "Cancel" on GitHub's page
        answer = RedirectResponse("/?login=cancelled", 303)
    else:
        try:
            github_id, name = who_is(code, verifier)
        except (httpx.HTTPError, KeyError, ValueError):
            answer = RedirectResponse("/?login=failed", 303)
        else:
            answer = RedirectResponse(target, 303)
            key = secrets.token_urlsafe(32)
            life = timedelta(days=config.SESSION_DAYS)
            with Session.begin() as s:
                s.execute(delete(Login).where(Login.expires_at < func.now()))
                s.add(Login(key=digest(key), github_id=github_id, login=name, expires_at=func.now() + life))
            answer.set_cookie("session", key, max_age=int(life.total_seconds()), httponly=True, samesite="lax", secure=SECURE)
    answer.delete_cookie("login", path="/api/auth")
    return answer


def who_is(code, verifier):
    token = http.post("https://github.com/login/oauth/access_token", data={
        "client_id": config.GITHUB_CLIENT_ID, "client_secret": config.GITHUB_CLIENT_SECRET, "code": code,
        "redirect_uri": f"{config.PUBLIC_URL}/api/auth/callback", "code_verifier": verifier},
        ).raise_for_status().json()["access_token"]
    person = http.get("https://api.github.com/user", headers={"Authorization": f"Bearer {token}"}).raise_for_status().json()
    return person["id"], person["login"]


@router.post("/logout", status_code=204)
def logout(request: Request, _: Viewer):
    with Session.begin() as s:
        s.execute(delete(Login).where(Login.key == digest(request.cookies.get("session", ""))))
    answer = Response(status_code=204)
    answer.delete_cookie("session")
    return answer


@router.get("/me")
def me(user: Viewer):
    return {"login": user.login, "role": user.role, "max_services": config.MAX_SERVICES, "org": config.ORG,
            "service_url": config.SERVICE_URL, "notice": config.NOTICE}
