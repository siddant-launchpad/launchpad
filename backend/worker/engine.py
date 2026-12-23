"""Runs the saved workflows. One tick = one attempt at one step of one run, then the result is saved.

If the worker dies, Postgres drops its lock on the run and the next worker repeats the attempt.
So every step must be safe to repeat: it first looks whether its work was already done.
"""
import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select

from core.db import Audit, Log, Run, Service, Session, Step
from core.errors import NotYet, Permanent
from worker import steps

log = logging.getLogger("worker")
ENDED = func.clock_timestamp()   # now() is when the transaction began, which is before the attempt

FLOWS = {"create": ["check", "repo", "code", "build", "image", "gitops", "healthy"],
         "release": ["image", "gitops", "healthy"],
         "rollback": ["image", "gitops", "healthy"],
         "settings": ["settings", "applied"],
         "drill": ["break_it", "noticed", "repaired", "clean_up"],
         "delete": ["remove_gitops", "wait_gone", "remove_repo"]}
# What undoes a step that was started. A step that never started has nothing to undo.
UNDO = {"create": [("gitops", "remove_gitops"), ("gitops", "wait_gone"), ("repo", "remove_repo")],
        "release": [("gitops", "restore")], "rollback": [("gitops", "restore")], "settings": [("settings", "restore")],
        "drill": [("break_it", "clean_up")]}
VERSIONED = {"create", "release", "rollback"}   # these change which version is live
CLEANUPS = {"remove_gitops", "wait_gone", "remove_repo", "restore", "clean_up"}
MINUTES = {"build": 30, "healthy": 30,   # how long a step may take. Both depend on the internet connection
           "noticed": 6, "repaired": 14}   # an approval ends after 12
DEFAULT_MINUTES, CLEANUP_MINUTES = 10, 30


@dataclass
class Job:
    """What a step may know about its run."""
    run_id: str
    kind: str
    name: str
    template: str
    postgres: bool
    valkey: bool
    repo_id: int | None
    live_digest: str | None
    data: dict


def start(s, service, kind, actor, data=None):
    """Save a new run with all its steps. The worker picks it up."""
    run = Run(service=service, kind=kind, actor=actor, data=data or {},
              steps=[Step(position=i, name=name) for i, name in enumerate(FLOWS[kind])])
    s.add(run)
    s.add(Audit(actor=actor, action=kind, service=service.name, detail=data or {}))
    return run


def tick():
    """Do one piece of work. False if there is none."""
    with Session.begin() as s:
        run = s.scalar(select(Run).where(Run.finished_at.is_(None), Run.run_after <= func.now())
                       .order_by(Run.run_after).limit(1).with_for_update(skip_locked=True))
        if run is None:
            return False
        step = next((step for step in run.steps if step.status in ("waiting", "running")), None)
        if step is None:
            finish(s, run)
            return True
        begin(run.id, step.position)   # its own transaction, so everyone sees the step running, and a kill can't undo it
        s.refresh(step)
        attempt(s, run, step)
        watch_build(s, run)
        return True


def begin(run_id, position):
    with Session.begin() as s:
        step = s.get(Step, (run_id, position))
        now = s.scalar(select(func.now()))
        if step.touched_at:   # a gap over a minute means Launchpad was off: that time doesn't count
            step.spent += min((now - step.touched_at).total_seconds(), 60)
        step.status, step.attempts, step.touched_at = "running", step.attempts + 1, now
        step.started_at = step.started_at or now


def attempt(s, run, step):
    v = run.service
    job = Job(run.id, run.kind, v.name, v.template, v.postgres, v.valkey, run.data.get("repo_id") or v.repo_id, v.digest,
              dict(run.data))
    try:
        result = getattr(steps, step.name)(job) or {}
    except Permanent as exc:
        fail(s, run, step, str(exc))
    except Exception as exc:   # NotYet = still waiting. Anything else may be a network problem: try again, more slowly
        waiting = isinstance(exc, NotYet)
        minutes = CLEANUP_MINUTES if step.name in CLEANUPS else MINUTES.get(step.name, DEFAULT_MINUTES)
        step.error = str(exc) or type(exc).__name__
        if not waiting:
            step.errors += 1
            log.warning("%s %s: %s", v.name, step.name, step.error)
        if step.spent > minutes * 60:
            fail(s, run, step, f"Gave up after {minutes} minutes. Last answer: {step.error}")
        else:
            run.run_after = func.now() + timedelta(seconds=exc.seconds if waiting else min(60, 2 ** step.errors))
    else:
        step.status, step.error, step.result, step.finished_at = "done", None, result, ENDED
        run.data = run.data | result
        run.run_after = func.now()
        log.info("%s %s: done %s", v.name, step.name, result)


def watch_build(s, run):
    """Save the build's parts and logs for the website. Only for show, so trouble here never touches the run itself."""
    if run.kind not in ("create", "release") or "commit" not in run.data:
        return
    v = run.service
    job = Job(run.id, run.kind, v.name, v.template, v.postgres, v.valkey, None, None, run.data)
    try:
        parts, ended = steps.build_parts(job)
        run.parts = parts or run.parts
        known = set(s.scalars(select(Log.job).where(Log.run_id == run.id)))
        for name in ended.keys() - known:
            if text := steps.build_log(job, ended[name]):
                s.add(Log(run_id=run.id, job=name, text=text))
    except Exception as exc:
        log.warning("%s: can't read the build's progress: %s", v.name, exc)


def fail(s, run, step, message):
    log.error("%s %s: failed: %s", run.service.name, step.name, message)
    step.status, step.error, step.finished_at = "failed", message, ENDED
    run.run_after = func.now()
    if step.name in CLEANUPS:   # say what is left, and go on with the rest of the cleanup
        run.leftovers = run.leftovers + [{"step": step.name, "message": message}]
        return
    run.status, run.error = "undoing", f"{step.name}: {message}"
    started = {step.name for step in run.steps if step.started_at}
    for later in run.steps:
        if later.status == "waiting":
            later.status = "skipped"
    undo = [cleanup for forward, cleanup in UNDO[run.kind] if forward in started]
    run.steps.extend(Step(position=len(run.steps) + i, name=name) for i, name in enumerate(undo))


def finish(s, run):
    v, data = run.service, run.data
    if run.status == "running" and not run.leftovers:
        run.status = "succeeded"
    else:
        run.status = "failed" if run.leftovers else "undone"
    if run.status == "succeeded" and run.kind in VERSIONED:
        v.status, v.commit, v.digest = "live", data["commit"], data["digest"]
        v.build_id = data["build_id"]
    elif run.kind in ("create", "delete"):
        in_cluster = any(left["step"] != "remove_repo" for left in run.leftovers)
        v.status = "stuck" if in_cluster else "gone"
    v.repo_id = data.get("repo_id") or v.repo_id
    run.finished_at = ENDED
    s.add(Audit(actor="launchpad", action=f"{run.kind} {run.status}", service=v.name,
                detail={"run": run.id, "error": run.error, "leftovers": run.leftovers}))


def active_run(s, service):
    return s.scalar(select(Run).where(Run.service_id == service.id, Run.finished_at.is_(None)))


def services(s, *statuses):
    return s.scalars(select(Service).where(Service.status.in_(statuses)).order_by(Service.name)).all()
