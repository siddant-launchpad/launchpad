"""Metrics, alerts and logs, from Self-Heal's Prometheus and Loki. Read only.

Every query is written here, for one service's namespace. A visitor chooses a period and a search text, never a query."""
import json
import math
import time

import httpx

from core import config

REAL = 'path!~"/healthz|/readyz|/metrics|/faults.*"'   # requests of real users, like in the chart's alerts
POINTS = 120
PROBLEMS = ' | detected_level=~"warn|error|critical|fatal"'   # Loki's own guess, so a plain traceback counts too
LINES = 200


def ask(url, params):
    r = httpx.get(url, params=params, timeout=10)
    r.raise_for_status()
    return r.json()["data"]


def number(text):
    """None for NaN, which is Prometheus' answer to 0/0: no traffic."""
    value = float(text)
    return value if math.isfinite(value) else None


def alerts():
    """What fires right now, per service namespace."""
    found, seen = {}, set()
    # The budget alert can fire as critical and as warning at once. Show it once, as critical
    everything = ask(f"{config.PROMETHEUS}/api/v1/alerts", {})["alerts"]
    for a in sorted(everything, key=lambda a: a["labels"].get("severity") != "critical"):
        labels = a["labels"]
        key = (labels["alertname"], labels.get("namespace"), labels.get("store"))
        ours = labels["alertname"].startswith("Service") and labels.get("namespace", "").startswith("svc-")
        if ours and a["state"] == "firing" and key not in seen:
            seen.add(key)
            found.setdefault(labels["namespace"], []).append(
                {"name": labels["alertname"], "severity": labels.get("severity"), "store": labels.get("store"),
                 "since": a["activeAt"], "summary": a["annotations"].get("summary", "")})
    return found


def measured():
    """{(namespace, container): "api" or "worker"} for everything that gives numbers an alert can use."""
    found = ask(f"{config.PROMETHEUS}/api/v1/query", {"query":
                'count by (__name__, namespace, container) ({__name__=~"http_requests_total|worker_queue_depth"})'})["result"]
    kinds = {}
    for x in found:   # a worker answers requests too, for its probes and new jobs
        m = x["metric"]
        key = m.get("namespace"), m.get("container")
        kinds[key] = "worker" if m["__name__"] == "worker_queue_depth" else kinds.get(key, "api")
    return kinds


def charts(name, template, window):
    """Title, unit, query, and the line where trouble starts."""
    ns = f'namespace="svc-{name}"'
    memory = ("Memory", "bytes", f'max(container_memory_working_set_bytes{{{ns},container="{name}"}})',
              ("Limit", f'max(kube_pod_container_resource_limits{{{ns},container="{name}",resource="memory"}})'))
    if template == "python-worker":
        return [("Jobs finished", "per second", f"sum(rate(worker_jobs_processed_total{{{ns}}}[{window}]))", None),
                ("Failed jobs", "share", f'(sum(rate(worker_jobs_processed_total{{{ns},result="error"}}[{window}])) or vector(0))'
                                         f" / sum(rate(worker_jobs_processed_total{{{ns}}}[{window}]))", None),
                ("Jobs waiting", "count", f'max(worker_queue_depth{{{ns},queue="jobs"}})', None), memory]
    every = f"sum(rate(http_requests_total{{{ns},{REAL}}}[{window}]))"
    failed = f'sum(rate(http_requests_total{{{ns},{REAL},status=~"5.."}}[{window}]))'
    return [("Requests", "per second", every, None),
            ("Failed requests", "share", f"({failed} or vector(0)) / {every}", ("Alert", "vector(0.05)")),
            ("Slowest 5%", "seconds",
             f"histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{ns},{REAL}}}[{window}])))",
             ("Alert", "vector(1)")), memory]


def metrics(name, template, hours):
    """The charts of one service, on one shared time axis, and how much of its error budget is left."""
    def now(query):
        found = ask(f"{config.PROMETHEUS}/api/v1/query", {"query": query})["result"]
        return number(found[0]["value"][1]) if found else None

    step = hours * 3600 // POINTS
    end = int(time.time()) // step * step   # fixed marks, so the lines don't wobble from one answer to the next
    times = [end - step * (POINTS - i) for i in range(POINTS + 1)]
    drawn = []
    for title, unit, query, line in charts(name, template, f"{max(60, step)}s"):
        found = ask(f"{config.PROMETHEUS}/api/v1/query_range",
                    {"query": query, "start": times[0], "end": times[-1], "step": step})["result"]
        known = {int(at): number(value) for at, value in found[0]["values"]} if found else {}
        drawn.append({"title": title, "unit": unit, "values": [known.get(at) for at in times],
                      "line": line and {"name": line[0], "value": now(line[1])}})
    slo = f'{{sloth_service="svc-{name}"}}'
    return {"times": times, "charts": drawn, "goal": {"objective": now(f"slo:objective:ratio{slo}"),
                                                      "left": now(f"slo:period_error_budget_remaining:ratio{slo}")}}


def logs(name, hours, search="", problems=False):
    """The newest lines of the service's own pods, newest first. `search` is quoted, so it never becomes a query."""
    query = f'{{namespace="svc-{name}",app="{name}"}}'
    if problems:
        query += PROBLEMS
    if search:
        query += f" |= {json.dumps(search, ensure_ascii=False)}"
    found = ask(f"{config.LOKI}/loki/api/v1/query_range",
                {"query": query, "limit": LINES, "start": time.time_ns() - hours * 3600 * 10**9, "direction": "backward"})
    lines = [(int(at), stream["stream"].get("pod", ""), text) for stream in found["result"] for at, text in stream["values"]]
    return [line(*entry) for entry in sorted(lines, reverse=True)[:LINES]]


def line(at, pod, text):
    try:
        entry = json.loads(text)
        # A service can log anything under these names, and the page expects text
        level, message = (v if isinstance(v, str) else json.dumps(v) for v in (entry.pop("level"), entry.pop("msg")))
    except (ValueError, KeyError, TypeError, AttributeError):   # not from service_kit: show it as it is
        level, message, entry = None, text.rstrip("\n"), {}
    for known in ("ts", "service"):
        entry.pop(known, None)
    return {"id": f"{at}-{pod}", "at": at // 10**6, "pod": pod, "level": level, "message": message, "more": entry}
