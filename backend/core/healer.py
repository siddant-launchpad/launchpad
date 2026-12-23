"""The healer (Self-Heal's engine): what it says about protection and incidents, and answers to its questions.

It decides everything by itself and works without Launchpad. Here, Launchpad only asks and passes on a click."""
import httpx

from core import config


def ask(method, path, **more):
    key = {"Authorization": f"Bearer {config.HEALER_TOKEN}"}
    r = httpx.request(method, f"{config.HEALER}/api{path}", headers=key, timeout=10, **more)
    r.raise_for_status()
    return r.json()


def target(name):
    return f"svc-{name}/{name}"


def incidents(service=None):
    return ask("GET", "/incidents", params={"service": service} if service else {})


def answer(approval, approve, by):
    return ask("POST", f"/approvals/{approval}", json={"approve": approve, "by": by})["result"]


def protection(name, wanted):
    """Does the healer itself confirm the level that the cluster shows? Only then may the website say "Protected"."""
    if wanted is None:
        return {"level": None, "confirmed": False, "problem": None}
    try:
        seen = ask("GET", f"/protection/{target(name)}")
    except (httpx.HTTPError, ValueError):
        problem = "The healer doesn't answer."
    else:
        if not seen["opted_in"]:
            problem = "The healer can't see it yet."
        elif seen["problem"]:
            problem = f"The healer only watches: {seen['problem']}."
        elif seen["level"] != wanted:
            problem = f"The healer still sees the level {seen['level']}."
        elif wanted != "watch" and seen["may_change"] is not True:
            problem = "The healer has no rights here yet."
        else:
            problem = None
    return {"level": wanted, "confirmed": problem is None, "problem": problem}
