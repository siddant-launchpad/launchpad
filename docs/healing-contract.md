# Healing contract

What a healer may rely on, for any app. **The alerts and `depends-on` work since Phase 5. The switch, the levels and the healer's side come in Phase 6.**

## Alerts

A healer acts on the alert's **name** and **labels**, never on its text. Names are fixed: renaming one breaks a healer.

| Alert | Means | For |
|---|---|---|
| `ServiceHighErrorRate` | More than 5% of requests fail, for a minute | api |
| `ServiceHighLatency` | The slowest 5% of requests take over a second, for a minute | api |
| `ServiceQueueStuck` | Jobs wait and none finishes, for 3 minutes | worker |
| `ServiceDown` | No pod is ready, for 3 minutes | both |
| `ServiceCrashLooping` | A container keeps crashing | both |
| `ServiceOutOfMemory` | A container was killed, most likely at its memory limit | both |
| `ServiceStoreDown` | Its Postgres or Valkey is not ready, for a minute | with a store |
| `ServiceErrorBudgetBurn` | It fails so often that it will miss its goal (SLO). **About the last hours, not about now: never a reason to act by itself** | both |

Every alert has these labels:

| Label | Example | |
|---|---|---|
| `namespace`, `service` | `svc-orders`, `orders` | Together they name the target. A service name alone is not unique |
| `kind` | `api` | `api` or `worker` |
| `severity` | `critical` | `critical`: users notice it. `warning`: they will |
| `store` | `postgres` | Only on `ServiceStoreDown` |

"No traffic" is never an alert. Probes, scrapes and the test switches don't count as requests.

## Settings

Labels and annotations on the Rollout. For apps that Launchpad didn't create: the same settings in one enrolment file per app, plus its namespace.

```yaml
labels:
  selfheal.launchpad/enabled: "true"
  selfheal.launchpad/service: orders
  selfheal.launchpad/kind: api          # api | worker
annotations:
  selfheal.launchpad/level: ask         # watch | ask | auto
  selfheal.launchpad/runbooks: restart-service,scale-up
  selfheal.launchpad/max-replicas: "3"
  selfheal.launchpad/depends-on: payments,emails
```

- They come from `launchpad-gitops` only. A service can't change its own level or limits from its own repo.
- Missing or invalid means **watch**: detect and explain, never change anything.
- `depends-on` names other services. If one of those is broken too, the healer acts on that one.

| Level | Behaviour |
|---|---|
| **watch** (default) | Detects and explains |
| **ask** | Suggests a fix and waits for approval |
| **auto** | Runs low-risk fixes itself. Risky ones still need approval |

## Safety rules for the healer

- Rights in the enrolled namespace only, created and removed with the switch. No cluster-wide write access.
- It reads the level again just before acting.
- Limits count per namespace and service, with an overall cap.
- If the cause is unclear, it asks. An approval never expires silently.
- It works without Launchpad and without the AI.
