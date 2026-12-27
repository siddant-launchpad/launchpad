"""__SERVICE__: a background worker. Put your work in handle().

Other services add jobs with POST /jobs. A job moves from the Valkey list `jobs` to `processing` while it runs
and is removed when it finishes. Interrupted jobs run again after a restart, so a job can run twice:
make handle() safe to repeat.
"""
import json
import logging
import os
import threading
import uuid
from contextlib import asynccontextmanager

import redis
from fastapi import HTTPException
from prometheus_client import Counter, Gauge

from service_kit import create_app, log_event

MAX_ATTEMPTS = 3

# retry=None: the client's hidden retries can hang for a minute. The loop below retries instead.
queue = redis.Redis(host=os.getenv("VALKEY_HOST", "localhost"), socket_connect_timeout=2, socket_timeout=5, retry=None)
stopping = threading.Event()

JOBS_DONE = Counter("worker_jobs_processed_total", "Jobs processed", ["result"])
QUEUE_DEPTH = Gauge("worker_queue_depth", "Jobs per list, -1 if Valkey is unreachable", ["queue"])
LAST_JOB = Gauge("worker_last_job_timestamp_seconds", "Unix time the last job finished")


def handle(data: dict):
    """Your work goes here. Raise an exception to have the job tried again (3 attempts in total)."""
    log_event("working on a job", keys=sorted(data))


def depth(name):
    try:
        return queue.llen(name)
    except redis.RedisError:
        return -1


for name in ("jobs", "processing", "failed"):
    QUEUE_DEPTH.labels(name).set_function(lambda name=name: depth(name))


def read(raw):
    """The job, or None if it isn't one: anything in this namespace can write to the list."""
    try:
        job = json.loads(raw)
        return {"id": job["id"], "attempt": int(job["attempt"]), "data": job["data"]}
    except (ValueError, KeyError, TypeError):
        return None


def set_aside(raw):
    with queue.pipeline(transaction=True) as tx:
        tx.lrem("processing", 1, raw)
        tx.lpush("failed", raw)
        tx.execute()
    JOBS_DONE.labels("error").inc()
    log_event("job can't be read", logging.ERROR, next="failed")


def finish(raw, job):
    """Run one job, then take it off `processing`: done, back in the queue, or given up on."""
    result, target = "ok", None
    try:
        handle(job["data"])
    except Exception as exc:
        result, target = "error", "jobs" if job["attempt"] < MAX_ATTEMPTS else "failed"
        log_event("job failed", logging.ERROR, exc_info=exc, job=job["id"], attempt=job["attempt"], next=target)
    with queue.pipeline(transaction=True) as tx:   # both or neither, so a job is never lost in between
        tx.lrem("processing", 1, raw)
        if target:
            tx.lpush(target, json.dumps({**job, "attempt": job["attempt"] + 1}))
        tx.execute()
    JOBS_DONE.labels(result).inc()
    LAST_JOB.set_to_current_time()


def work():
    recovered = False
    while not stopping.is_set():
        try:
            while not recovered:   # jobs a previous pod never finished go first
                recovered = queue.lmove("processing", "jobs", "RIGHT", "RIGHT") is None
            raw = queue.blmove("jobs", "processing", timeout=1, src="RIGHT", dest="LEFT")
            if raw is None:
                continue
            while app.state.faults.on("stuck"):   # test fault: hang while holding the job
                if stopping.wait(1):
                    return
            if job := read(raw):
                finish(raw, job)
            else:
                set_aside(raw)
        except redis.RedisError as exc:
            log_event("queue unavailable", logging.ERROR, error=type(exc).__name__)
            stopping.wait(2)


@asynccontextmanager
async def lifespan(_):
    stopping.clear()
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    yield
    stopping.set()
    thread.join(timeout=20)   # let the current job finish; Kubernetes waits 30 s in total


app = create_app(ready=queue.ping, extra_faults=["stuck"], lifespan=lifespan)


@app.post("/jobs", status_code=202)
def add_job(data: dict):
    job = {"id": uuid.uuid4().hex, "attempt": 1, "data": data}
    try:
        queue.lpush("jobs", json.dumps(job))
    except redis.RedisError as exc:
        log_event("job rejected", logging.ERROR, error=type(exc).__name__)
        raise HTTPException(503, "queue unavailable") from exc
    return {"id": job["id"]}
