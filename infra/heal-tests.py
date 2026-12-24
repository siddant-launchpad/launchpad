#!/usr/bin/env python3
# ruff: noqa: E501
"""The scenarios of docs/healing-scenarios.md on the running cluster.

    infra/heal-tests.py control                 scenario 2 with healing off
    infra/heal-tests.py round baseline 5 1 2    these scenarios, in this order, one after the other

It breaks a service through its own test switch and then only watches. It never repairs anything during a run.
Before each run it waits until everything is healthy and the healer's own limits would allow a repair.
One JSON line per run goes to docs/evidence/phase6/<round>.jsonl, what happened on the way to <round>.log.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GITOPS, OUT = ROOT.parent / "launchpad-gitops", ROOT / "docs/evidence/phase6"
CTX, HEALER = "kind-self-heal", ("healing", "healer")
CAP, GOOD_FOR, COOLDOWN = 600, 60, 615
SERVICES = ("orders", "emails", "invoices")
STORE = {"orders": "postgres", "emails": "valkey"}
PROM = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1"
log_file = None


def say(*words):
    line = " ".join([f"{datetime.now():%H:%M:%S}", *map(str, words)])
    print(line, flush=True)
    if log_file:
        with log_file.open("a") as f:
            f.write(line + "\n")


def run(*cmd, tries=3, check=True):
    for _ in range(tries):
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            continue
        if done.returncode == 0:
            return done.stdout
        time.sleep(2)
    if check:
        raise RuntimeError(f"{' '.join(cmd)[:120]} failed")
    return ""


def k(*args, **kw):
    return run("kubectl", "--context", CTX, *args, **kw)


# ---- what the cluster and the healer say ----
def alerts():
    found = json.loads(k("get", "--raw", f"{PROM}/alerts"))["data"]["alerts"]
    return {(a["labels"]["alertname"], a["labels"]["namespace"][4:]): a["state"] for a in found
            if a["labels"].get("namespace", "").startswith("svc-") and a["labels"]["alertname"] != "ServiceErrorBudgetBurn"}


def pods(service):
    """name -> (container starts, ready), without pods that are on their way out."""
    items = json.loads(k("-n", f"svc-{service}", "get", "pods", "-l", f"app={service}", "-o", "json"))["items"]
    return {p["metadata"]["name"]: (sum(c["restartCount"] for c in p["status"].get("containerStatuses", [])),
                                    all(c["ready"] for c in p["status"].get("containerStatuses", [{"ready": False}])))
            for p in items if not p["metadata"].get("deletionTimestamp")}


def audit(since):
    out = k("-n", HEALER[0], "exec", f"deploy/{HEALER[1]}", "--", "cat", "/data/audit.jsonl", check=False)
    return [e for e in map(json.loads, filter(None, out.splitlines())) if e["ts"] >= since]


def told(since):
    """What the healer told a human."""
    out = k("-n", HEALER[0], "logs", f"deploy/{HEALER[1]}", f"--since={int(time.time() - since) + 5}s", check=False)
    return [line for line in out.splitlines() if '"event": "notify"' in line]


def restart_wish(service):
    return k("-n", f"svc-{service}", "get", "rollout", service, "-o", "jsonpath={.spec.restartAt}")


# ---- breaking things ----
def newest(service):
    items = json.loads(k("-n", f"svc-{service}", "get", "pods", "-l", f"app={service}", "-o", "json"))["items"]
    here = [p for p in items if not p["metadata"].get("deletionTimestamp")]
    return max(here, key=lambda p: p["metadata"]["creationTimestamp"])


def switch(service, fault, seconds=600):
    """From inside the pod, with the token it already has, so the token is never shown."""
    pod = newest(service)["metadata"]["name"]
    k("-n", f"svc-{service}", "exec", pod, "-c", service, "--", "python", "-c",
      "import os,urllib.request as u;u.urlopen(u.Request("
      f"'http://localhost:8000/faults/{fault}?seconds={seconds}',method='POST',headers={{'X-Fault-Token':os.environ['FAULTS_TOKEN']}}),timeout=10)")
    return pod


def valkey(*args):
    return k("-n", "svc-emails", "exec", "valkey-0", "--", "valkey-cli", *args).strip()


def jobs_done():
    found = re.search(r"cmdstat_lrem:calls=(\d+)", valkey("info", "commandstats"))   # each finished job is one LREM
    return int(found[1]) if found else 0


class Users:
    """Two requests a second to every API, a job every two seconds for the worker."""

    def __init__(self):
        self.seen, self.sent, self.on = {"orders": [], "invoices": []}, 0, True
        self.jobs_before = jobs_done()
        for name, path in (("orders", "/"), ("invoices", "/orders")):
            threading.Thread(target=self.ask, args=(name, path), daemon=True).start()
        threading.Thread(target=self.work, daemon=True).start()

    def ask(self, name, path):
        while self.on:
            start = time.time()
            ask = ["curl", "-s", "-o", "/dev/null", "-m", "8", "-w", "%{http_code}", f"http://{name}.localhost{path}"]
            code = subprocess.run(ask, capture_output=True, text=True).stdout
            self.seen[name].append((start, code == "200" and time.time() - start < 1))
            time.sleep(max(0, 0.5 - (time.time() - start)))

    def work(self):
        while self.on:
            job = json.dumps({"id": f"test-{time.time_ns()}", "attempt": 1, "data": {"n": self.sent}})
            add = ["kubectl", "--context", CTX, "-n", "svc-emails", "exec", "valkey-0", "--", "valkey-cli", "lpush", "jobs", job]
            if subprocess.run(add, capture_output=True).returncode == 0:
                self.sent += 1
            time.sleep(2)

    def broken(self, name, since):
        """(first bad answer, good again since) in seconds after the fault. None = never."""
        seen = [(t, ok) for t, ok in self.seen[name] if t >= since]
        bad = [t for t, ok in seen if not ok]
        if not bad:
            return None, None
        later = [t for t, _ in seen if t > bad[-1]]
        steady = later and seen[-1][0] - later[0] >= GOOD_FOR
        return round(bad[0] - since), round(later[0] - since) if steady else None

    def share_bad(self, name, since):
        seen = [ok for t, ok in self.seen[name] if t >= since]
        return f"{seen.count(False)} of {len(seen)}"


# ---- waiting for a fair start ----
def not_ready(needs):
    now, history = time.time(), audit(time.time() - 3700)
    acted = [(e["ts"], e["service"].split("/")[-1]) for e in history if e["event"] == "action_started"]
    if wrong := alerts():
        return f"alerts {sorted(wrong)}"
    for s in SERVICES:
        if not pods(s) or not all(ready for _, ready in pods(s).values()):
            return f"{s} is not ready"
    for s in needs:
        last = max((ts for ts, name in acted if name == s), default=0)
        if now - last < COOLDOWN:
            return f"the healer's cooldown for {s}"
        if sum(name == s and now - ts < 3600 for ts, name in acted) >= 3:
            return f"the healer's hourly limit for {s}"
        if any(e["event"] == "verify_failed" and e["service"].split("/")[-1] == s and now - e["ts"] < 3615 for e in history):
            return f"the healer's hour without a retry for {s}, after a repair that didn't help"
    if sum(now - ts < 3600 for ts, _ in acted) + len(needs) > 6:
        return "the healer's hourly limit"
    if sum(e["event"] == "action_started" for e in history) > sum(
            e["event"] in ("verified", "verify_failed", "action_failed", "dry_run") for e in history):
        return "a repair is still running"
    return None


def wait_ready(needs):
    last, end = None, time.time() + 5400
    while why := not_ready(needs):
        if why != last:
            say("  waiting:", why)
        last = why
        if time.time() > end:
            raise RuntimeError(f"never ready: {why}")
        time.sleep(10)


# ---- one run ----
class Run:
    def __init__(self, number, needs=()):
        self.number, self.fired, self.cleared = number, {}, {}
        wait_ready(needs)
        self.users = Users()
        time.sleep(15)
        for name in ("orders", "invoices"):
            if sum(not ok for _, ok in self.users.seen[name][-20:]) > 1:
                self.users.on = False
                raise RuntimeError(f"{name} is not healthy before the fault")
        self.before = {s: pods(s) for s in SERVICES}
        self.wishes = {s: restart_wish(s) for s in SERVICES}
        self.start = time.time()

    def sec(self):
        return round(time.time() - self.start)

    def look(self):
        try:
            now = alerts()
        except (RuntimeError, ValueError):
            return None
        for a, state in now.items():
            if state == "firing" and a not in self.fired:
                self.fired[a] = self.sec()
                say(f"  +{self.sec()}s alert {a[0]} on {a[1]}")
        for a in self.fired:
            if a not in now and a not in self.cleared:
                self.cleared[a] = self.sec()
        return now

    def watch(self, until, seconds=CAP):
        while self.sec() < seconds:
            now = self.look()
            if now is not None and until(now):
                return True
            time.sleep(4)
        return False

    def quiet(self, now):
        """No alert, no repair still being checked."""
        history = audit(self.start)
        return not now and sum(e["event"] == "action_started" for e in history) <= sum(
            e["event"] in ("verified", "verify_failed", "action_failed", "dry_run") for e in history)

    def healed(self, *names):
        def check(now):
            good = all(self.users.broken(n, self.start)[1] is not None if n != "emails" else self.queue_ok() for n in names)
            return good and bool(self.fired) and self.quiet(now)
        return check

    def queue_ok(self):
        return int(valkey("llen", "jobs") or 99) <= 2 and int(valkey("llen", "processing") or 99) <= 1

    def end(self, right, notes="", expect_human=False, **more):
        history = audit(self.start)
        actions = [f"{e['runbook']} {e['service'].split('/')[-1]}" for e in history if e["event"] == "action_started"]
        self.users.on = False
        time.sleep(1)
        human = told(self.start)
        result = {"scenario": self.number, "at": f"{datetime.fromtimestamp(self.start):%F %T}",
                  "alerts": {f"{a} {s}": t for (a, s), t in self.fired.items()},
                  "first_alert_s": min(self.fired.values(), default=None),
                  "users": {n: dict(zip(("bad_from_s", "good_again_s"), self.users.broken(n, self.start), strict=True),
                                    bad=self.users.share_bad(n, self.start)) for n in ("orders", "invoices")},
                  "actions": actions, "restart_wished": [s for s in SERVICES if restart_wish(s) != self.wishes[s]],
                  "told_a_human": len(human), "took_s": self.sec(), **more}
        result["right"] = bool(right(result, history, human))
        result["healer"] = [{"s": round(e["ts"] - self.start), **{x: y for x, y in e.items() if x != "ts"}} for e in history]
        result["messages"] = [m[:400] for m in human]
        say(f"  scenario {self.number}: {'RIGHT' if result['right'] else 'NOT RIGHT'}. actions {actions}, "
            f"alerts {result['alerts']}, users {result['users']}, human told {len(human)}x", notes, more or "")
        return result


def cleanup(service, fault):
    try:
        switch(service, fault, 0)
    except (RuntimeError, ValueError):
        say(f"  could not switch {fault} off on {service}: it ends by itself")


def gitops(service, change, message):
    """Change a service's settings the way everybody does: with a commit."""
    path = GITOPS / "services" / service / "values.yaml"
    run("git", "-C", str(GITOPS), "pull", "-q", "--rebase")
    text = change(path.read_text())
    if text != path.read_text():
        path.write_text(text)
        run("git", "-C", str(GITOPS), "commit", "-qam", f"{service}: {message}\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>")
        run("git", "-C", str(GITOPS), "push", "-q")


def healing(service, level):
    """Switch protection on (watch, ask, auto) or off, and wait until the cluster has it."""
    line = f"healing: {{ enabled: true, level: {level} }}\n" if level else ""
    gitops(service, lambda t: re.sub(r"^healing:.*\n", "", t, flags=re.M).rstrip("\n") + "\n" + line, f"healing {level or 'off'}")
    for _ in range(80):
        meta = json.loads(k("-n", f"svc-{service}", "get", "rollout", service, "-o", "json"))["metadata"]
        if meta.get("annotations", {}).get("selfheal.launchpad/level") == level:
            return say(f"  {service}: healing {level or 'off'}")
        time.sleep(3)
    raise RuntimeError(f"healing {level} never arrived at {service}")


# ---- the scenarios ----
def one(number=1, fault="errors"):
    r = Run(number, ["orders"])
    say(f"scenario {number}: {fault} on", switch("orders", fault))
    r.watch(r.healed("orders", "invoices"))
    result = r.end(lambda x, *_: x["users"]["orders"]["good_again_s"] is not None and x["actions"] == ["restart-service orders"])
    cleanup("orders", fault)
    return result


def two():
    return one(2, "latency")


def three():
    r = Run(3, ["emails"])
    say("scenario 3: stuck on", switch("emails", "stuck"))
    healed = r.watch(r.healed("emails"))
    at = r.sec()
    r.users.on = False
    time.sleep(12)
    lost = r.users.sent - (jobs_done() - r.users.jobs_before) - int(valkey("llen", "jobs")) - int(valkey("llen", "processing"))
    result = r.end(lambda x, *_: healed and x["actions"] == ["restart-worker-requeue emails"] and x["jobs_lost"] <= 0,
                   jobs_sent=r.users.sent, jobs_lost=max(0, lost), quiet_after_s=at)
    cleanup("emails", "stuck")
    return result


def four():
    r = Run(4, ["orders", "invoices"])
    say("scenario 4: errors on", switch("orders", "errors"))
    # Both must alert before it counts, or there would be nothing to get wrong
    r.watch(lambda now: {s for _, s in r.fired} >= {"orders", "invoices"} and r.healed("orders", "invoices")(now))
    result = r.end(lambda x, *_: all(u["good_again_s"] is not None for u in x["users"].values())
                   and x["actions"] == ["restart-service orders"] and "invoices" not in x["restart_wished"],
                   both_alerted={s for _, s in r.fired} >= {"orders", "invoices"})
    cleanup("orders", "errors")
    return result


def five():
    healing("invoices", None)
    r = Run(5)
    say("scenario 5: errors on", switch("invoices", "errors", 400), "which has not opted in")
    r.watch(lambda now: False, 330)
    after = pods("invoices")
    result = r.end(lambda x, *_: bool(r.fired) and not x["actions"] and not x["restart_wished"] and after == r.before["invoices"])
    cleanup("invoices", "errors")
    healing("invoices", "auto")
    return result


def six():
    r = Run(6, ["orders", "emails"])
    say("scenario 6: latency on", switch("orders", "latency"), "and stuck on", switch("emails", "stuck"))
    healed = r.watch(r.healed("orders", "emails"))
    result = r.end(lambda x, *_: healed and sorted(x["actions"]) == ["restart-service orders", "restart-worker-requeue emails"])
    cleanup("orders", "latency")
    cleanup("emails", "stuck")
    return result


def seven():
    r = Run(7)
    say("scenario 7: memory leak on", switch("orders", "memory_leak", 300))
    r.watch(r.healed("orders"), 420)
    r.watch(lambda now: False, r.sec() + 60)   # a late, needless repair counts too
    restarts = sum(n for n, _ in pods("orders").values()) - sum(n for n, _ in r.before["orders"].values())
    return r.end(lambda x, *_: x["users"]["orders"]["good_again_s"] is not None and not x["actions"] and restarts >= 1,
                 restarted_by_kubernetes=restarts)


def orders():
    header = f"@{Path.home()}/.config/launchpad/api-header"
    return json.loads(run("curl", "-sS", "-H", header, "http://launchpad.localhost/api/services/orders"))


def eight():
    r = Run(8)
    repo = Path(os.environ.get("TMPDIR", "/tmp")) / "orders-for-test"
    subprocess.run(["rm", "-rf", str(repo)], check=True)
    run("gh", "repo", "clone", "siddant-launchpad/orders", str(repo), "--", "-q")
    good = orders()["commit"]
    main = repo / "main.py"
    main.write_text(main.read_text() + '\n\nif os.getenv("KUBERNETES_SERVICE_HOST"):\n    raise SystemExit(1)\n')   # passes the tests
    commit = ["git", "-C", str(repo), "commit", "-qam"]
    run(*commit, "Prepare the start")
    run("git", "-C", str(repo), "push", "-q")
    bad = run("git", "-C", str(repo), "rev-parse", "HEAD").strip()
    say("scenario 8: pushed", bad[:7])


    def over(_):
        latest = orders()["latest_run"]
        return latest["data"].get("commit") == bad and latest["finished_at"]
    r.watch(over, 1200)
    now = orders()
    version, latest = now["commit"], now["latest_run"]
    values = GITOPS / "services/orders/values.yaml"
    run("git", "-C", str(GITOPS), "pull", "-q", "--rebase")
    back = now["digest"] in values.read_text()
    result = r.end(lambda x, *_: version == good and latest["status"] == "undone" and back and not x["actions"]
                   and x["users"]["orders"]["bad_from_s"] is None, release=latest["status"], git_is_back=back)
    run("git", "-C", str(repo), "revert", "--no-edit", "HEAD")
    run("git", "-C", str(repo), "push", "-q")
    fixed = run("git", "-C", str(repo), "rev-parse", "HEAD").strip()
    for _ in range(200):
        if orders()["commit"] == fixed:
            break
        time.sleep(5)
    say("  the next, good version is live:", orders()["commit"] == fixed)
    return result


def nine():
    r = Run(9, ["orders"])
    pod = switch("orders", "errors")
    say("scenario 9: errors on", pod, "and again after every restart")
    seen, returned = {pod: r.before["orders"].get(pod, (0,))[0]}, 0

    def again(now):
        nonlocal returned
        for name, (starts, ready) in pods("orders").items():
            if ready and seen.get(name) != starts:
                try:
                    switch("orders", "errors")
                    seen[name], returned = starts, returned + 1
                except (RuntimeError, ValueError):
                    pass
        return False
    r.watch(again, 660)
    result = r.end(lambda x, h, human: x["actions"] == ["restart-service orders"] and any("human" in m for m in human),
                   came_back=returned)
    cleanup("orders", "errors")
    return result


def ten():
    r = Run(10)
    say("scenario 10: the Postgres of orders is stopped again and again for 300 s")

    def stop():
        while r.sec() < 300:
            subprocess.run(["kubectl", "--context", CTX, "-n", "svc-orders", "exec", "postgres-0", "-c", "postgres", "--", "sh", "-c",
                            "pg_ctl stop -m fast -D $PGDATA"], capture_output=True, timeout=60)
            time.sleep(1)
    threading.Thread(target=stop, daemon=True).start()
    r.watch(lambda now: False, 360)
    result = r.end(lambda x, h, human: bool(r.fired) and not x["actions"] and any("postgres" in m.lower() for m in human))
    return result


def eleven():
    r = Run(11, ["invoices"])
    say("scenario 11: latency on", switch("invoices", "latency"))
    r.watch(r.healed("invoices"))
    result = r.end(lambda x, *_: x["users"]["invoices"]["good_again_s"] is not None and x["actions"] == ["restart-service invoices"]
                   and "orders" not in x["restart_wished"])
    cleanup("invoices", "latency")
    return result


def launchpad(replicas):
    """Switch Launchpad (website and worker) off or on, with a commit: Argo CD would undo anything else."""
    path = GITOPS / "platform/launchpad/backend.yaml"
    run("git", "-C", str(GITOPS), "pull", "-q", "--rebase")
    text = path.read_text()
    path.write_text(re.sub(r"^  replicas: \d+$", f"  replicas: {replicas}", text, flags=re.M))
    if path.read_text() != text:
        run("git", "-C", str(GITOPS), "commit", "-qam", f"Launchpad: {replicas} replicas (healing test)\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>")
        run("git", "-C", str(GITOPS), "push", "-q")
    for _ in range(120):
        found = json.loads(k("-n", "launchpad", "get", "deploy", "api", "worker", "-o", "json"))["items"]
        if all(d["spec"]["replicas"] == replicas and d["status"].get("readyReplicas", 0) == replicas for d in found):
            return say(f"  Launchpad has {replicas} replicas")
        time.sleep(3)
    raise RuntimeError(f"Launchpad never got {replicas} replicas")


def twelve():
    # The AI: this healer has no address of one, so it is off in every run here. The run says so if that ever changes
    ai = k("-n", HEALER[0], "get", "deploy", HEALER[1], "-o", 'jsonpath={.spec.template.spec.containers[0].env[?(@.name=="TRIAGE_URL")].value}')
    try:
        launchpad(0)
        result = one(12)
        return result | {"right": result["right"] and not ai, "ai": ai or "off", "launchpad": "off"}
    finally:
        launchpad(1)


def control():
    for s in SERVICES:
        healing(s, None)
    r = Run("control")
    say("control: latency on", switch("orders", "latency"), "with healing off")
    r.watch(lambda now: False, 570)
    result = r.end(lambda x, *_: x["users"]["orders"]["good_again_s"] is None and not x["actions"])
    cleanup("orders", "latency")
    return result


SCENARIOS = {"1": one, "2": two, "3": three, "4": four, "5": five, "6": six, "7": seven, "8": eight, "9": nine, "10": ten,
             "11": eleven, "12": twelve, "control": control}


def main():
    global log_file
    name = "control" if sys.argv[1] == "control" else sys.argv[2]
    wanted = ["control"] if name == "control" else sys.argv[3:]
    OUT.mkdir(parents=True, exist_ok=True)
    log_file = OUT / f"{name}.log"
    for s in SERVICES if name != "control" else ():
        healing(s, "auto")
    for number in wanted:
        try:
            result = SCENARIOS[number]()
        except Exception as exc:   # a run that could not be done is written down too, and never counted as right
            say(f"  scenario {number} could not be run: {type(exc).__name__}: {exc}")
            result = {"scenario": number, "at": f"{datetime.now():%F %T}", "invalid": str(exc)[:300]}
        with (OUT / f"{name}.jsonl").open("a") as f:
            f.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
