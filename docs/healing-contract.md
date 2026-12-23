# Healing contract

What a healer may rely on, for any app. The healer is [Self-Heal](https://github.com/siddanthosalli99/Self-Heal)'s engine, on its branch `launchpad-healing`.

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

Labels and annotations on the Rollout. For apps that Launchpad didn't create: the same ones on a ConfigMap `<namespace>.<name>` in the namespace `healing`. It comes from one file per app in `launchpad-gitops/enrolments/`, and the app itself is never changed.

```yaml
labels:
  selfheal.launchpad/enabled: "true"
  selfheal.launchpad/service: orders
  selfheal.launchpad/kind: api          # api | worker
annotations:
  selfheal.launchpad/level: ask         # watch | ask | auto
  selfheal.launchpad/runbooks: restart-service,scale-up
  selfheal.launchpad/max-replicas: "3"
  selfheal.launchpad/depends-on: payments,emails   # "shop/cart" for an app that isn't from Launchpad
  selfheal.launchpad/ai: "true"         # its logs and events may go to the AI adviser. Not there: they may not
```

- They come from `launchpad-gitops` only. A service can't change its own level or limits from its own repo.
- Without `enabled: "true"` the healer never touches a service. If another setting is missing or invalid, the level is **watch**: detect and explain, never change anything.
- `depends-on` names other services. If one of those is broken too, the healer acts on that one.

| Level | Behaviour |
|---|---|
| **watch** (default) | Detects and explains |
| **ask** | Suggests a fix and waits for approval |
| **auto** | Runs low-risk fixes itself. Risky ones still need approval |

## What the healer does with an alert

1. **Opted in?** No: it writes that down and stops.
2. **What is really broken?** If its own database or queue is down, or a service it needs, that is the cause. A healthy service is never restarted for somebody else's fault. The healer waits up to 10 minutes for the cause to be repaired.
3. **Is something going on already?** While another repair of the service runs, or a new version is on trial, it waits. Argo Rollouts settles a bad version by itself.
4. **Is there a fix?** One runbook per alert. For a crash loop, a killed container or a store that is down there is none, because a restart can't help. A human is told why.
5. **May it?** The level, the allowed runbooks, the kind of service and all limits are checked. Then it asks or acts.
6. **Did it help?** The alert has to stay clear for a minute. If it doesn't, a human is told, and the same fix isn't tried again for an hour.

## Safety rules for the healer

- Rights in the enrolled namespace only, created and removed with the switch. No cluster-wide rights at all. On **watch** it can only read.
- It reads the settings again right before acting. Kubernetes gives no answer: nothing is changed.
- Limits count per namespace and service: 10 minutes between two equal fixes, 3 actions an hour. Together at most 6 an hour.
- An approval ends after 12 minutes, and that is always logged and reported, also when the engine restarts.
- It works without Launchpad and without the AI. The AI only advises: a fix that the fixed rules would not choose always waits for a human.

## The healer's API

Only with a token, only for Launchpad: `GET /api/incidents`, `GET /api/protection/<namespace>/<name>` and `POST /api/approvals/<id>`. The website says "Protected" only when the second one confirms the level and the rights.
