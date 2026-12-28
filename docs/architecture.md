# Architecture

How Launchpad works today. Why it is built this way is in [adr/](adr/), one short file per decision.

## The parts

| Part | Job | What it may do |
|---|---|---|
| Website and API (`web/`, `backend/api`) | Shows everything, checks who may do what, saves requests | Its own database, and reading Prometheus and Loki. No access to the cluster, none to GitHub's repos |
| Worker (`backend/worker`) | Does the work: repos, commits, checks, health | GitHub through the GitHub App. In the cluster it only reads: namespaces, Applications, Rollouts and Deployments |
| Postgres | State of every service and run, the job queue, sessions, the activity log | Reached only by the API and the worker |
| Shared workflow (`.github/workflows/service.yml`) | Tests, builds, scans, pushes, lists the packages, signs | Runs on GitHub, called by each service's repo |
| [launchpad-gitops](https://github.com/siddant-launchpad/launchpad-gitops) | What should run in the cluster | Written by the worker and by me |
| Argo CD, Argo Rollouts | Make the cluster match that repo, step by step | Launchpad's project can't deploy into Self-Heal's namespaces |
| Healer ([Self-Heal](https://github.com/siddanthosalli99/Self-Heal)) | Repairs protected services | Rights only in the namespace of a protected service. Works without Launchpad |
| Kyverno | Refuses pods and Rollouts that break the rules | Asked only for namespaces with the label `launchpad/service: "true"` |

Argo CD, Argo Rollouts, Prometheus, Loki, Grafana and Sealed Secrets belong to [Self-Heal](https://github.com/siddanthosalli99/Self-Heal). Launchpad uses them and doesn't manage them.

## Creating a service

```mermaid
sequenceDiagram
    actor D as Developer
    participant A as API
    participant P as Postgres
    participant W as Worker
    participant G as GitHub
    participant C as Argo CD and cluster
    D->>A: name, template, extras
    A->>P: save a run with 7 steps
    A-->>D: live updates from here on
    W->>P: take the run (locked)
    W->>G: create the repo, commit the starter code
    G->>G: test, build, scan, push, SBOM, sign
    W->>G: did the build succeed? is the signature right?
    W->>G: commit the image digest to launchpad-gitops
    C->>G: Argo CD sees the commit
    C->>C: Kyverno checks, the service starts
    W->>C: healthy?
    W->>P: done
```

The steps are `check`, `repo`, `code`, `build`, `image`, `gitops` and `healthy`. Three rules make them safe:

- **Every step can run twice.** It first looks whether its work is already there. The run's id is written into the repo and the commits, so a restarted worker recognises its own work.
- **A run is locked in the database while the worker is on it.** If the worker dies, Postgres drops the lock at once and the step is tried again.
- **If a step fails for good, the run is undone** in reverse, and only what this run made. What can't be undone is named on the page.

## Releases

Every 30 seconds the worker asks GitHub for new successful builds on `main`. A new one becomes a release: `image`, `gitops`, `healthy`. Half of the traffic goes to the new version for two minutes. If it returns errors, gets slow or doesn't start, Argo Rollouts goes back to the old version, and Launchpad puts the old digest back in Git.

The limit of this: a fault that gets no traffic in those two minutes isn't noticed. That is what alerts and Roll back are for.

## Alerts, logs and metrics

The shared chart gives every service its alerts, one goal (SLO) and a Grafana dashboard. Nobody sets them up. The names are fixed in [healing-contract.md](healing-contract.md), because the healer will act on them.

- Prometheus decides if an alert fires. The worker asks for firing alerts together with its health check and stores them, so the list of services costs one database query.
- For charts and logs the API asks Prometheus and Loki when a page is open. It builds every query itself and puts the service's namespace in it. The browser sends only a time range and a search text, and the text is quoted.
- For a protected service, Alertmanager sends its alerts to the healer. For the others they are only shown on the website.

## Healing

```mermaid
flowchart LR
    switch([Level on the website]) --> commit[Commit in launchpad-gitops] --> argo[Argo CD]
    argo --> rights[Rights, alert route and settings in this one namespace]
    alert[Prometheus alert] --> healer{Healer: opted in? What is the cause? May I?}
    rights --> healer
    healer -->|auto| fix[Fix, then check for a minute]
    healer -->|ask| human[Question on the website]
    healer -->|watch, or no fix can help| explain[Explain]
    human --> fix
```

Everything that lets the healer act on a service is part of that service's own chart. Switching protection off removes the rights and the alert route together. The healer never needs Launchpad: the website only shows what it reports. The rules are in [healing-contract.md](healing-contract.md).

**Test protection** is a run with four steps: switch a real fault on, wait until the healer notices, follow it until the alert stays clear, and switch the fault off. The last step also runs when something fails. The fault ends by itself after 9 minutes.

## Rolling back

The API accepts only a version of this service that ran before and was healthy. The run has three steps:

1. `image`: is it still there, and is it signed by our workflow?
2. `gitops`: commit the earlier digest. Nothing else in the file changes.
3. `healthy`: wait until Argo CD has deployed exactly that version.

If it fails, the version from before the rollback comes back. The version you left isn't released again: only a new push is. The code in the service's repo stays as it is.

## Which service needs which

A developer ticks this in a service's settings. It becomes a commit (`dependsOn` in its `values.yaml`) and then the annotation `selfheal.launchpad/depends-on` on the Rollout. The worker reads it back from the cluster, so the map shows what is really deployed. It is what the developer declares, not measured traffic.

## One service in the cluster

Each service has its own namespace `svc-<name>` with a Rollout, a Service, a route (API only), limits, health checks, and a Postgres or Valkey if asked for. All of it comes from one shared chart, [charts/service](../charts/service). Each service pins the chart to a commit, so a change to the chart doesn't release every service at once.

A network fence keeps it apart. It can reach the internet and the public port of other services. It can't reach their databases, the Kubernetes API, the rest of the cluster or my home network.

## Previews

Every open pull request of a service gets a temporary copy, at `http://<service>-pr-<number>.localhost`. The worker compares the pull requests with the copies every 15 seconds or so and does the next bit of work. It keeps no plan, so it can stop anywhere.

1. The shared workflow builds, scans and signs the image, with the tag `pr-<number>-<commit>`. The signature says "pull request", not "main".
2. The worker checks that signature and commits a folder `previews/<service>-pr-<number>` to `launchpad-gitops`. An ApplicationSet makes it an app in the namespace `pre-<service>-<number>`.
3. Closed, merged, ended by hand or 24 hours old: the folder goes, and with it the namespace and its data.

- **At most two at once,** for my laptop's memory. The next one waits for a place.
- **Never for a fork.** Anybody could run code here with one.
- **No real secrets and no real data.** A copy gets its own empty Postgres or Valkey, with new passwords. It can't reach the other services, the cluster's API or the databases of others.
- **The image of a pull request can't run as the real service.** In `svc-*` namespaces Kyverno insists on a signature for `main`.
- A copy has no alerts, no healing and no canary.

## Who is trusted with what

| If someone takes over... | They can | They can't |
|---|---|---|
| a service's repo | Ship bad code for that service, properly signed | Skip the scan, change the rules, publish another service's image |
| the GitHub App's key | Write to `launchpad-gitops`, and so change what runs **and the rules**. Write to, archive or delete the service repos | Change the workflow that signs images: the App has no access to `launchpad` |
| the healer's pod | Restart, scale or stop a new version of services on "ask" or "auto". Read the settings of all protected ones | Anything in other namespaces. Deploy another image, read secrets, or raise its own level: that is in Git |
| the worker's pod | Everything the App's key can, because the key is in that pod | Talk to the cluster directly, except to read three kinds of objects |
| my GitHub account | Everything | |

The [threat model](threat-model.md) goes through this from the attacker's side.

## Commands for a running platform

| Command | What it does |
|---|---|
| `make up` | Starts the cluster if it is stopped and hands Launchpad to Argo CD. Then open http://launchpad.localhost |
| `make status` | Apps, broken pods, free RAM and the website |
| `make policies` | Offers good and bad pods to the running cluster: 17, or 24 while a preview of `orders` runs. Nothing is created |
| `make grafana` | Opens Grafana with a dashboard for each service |
| `make stop` | Pauses the whole cluster, **including Self-Heal**. Data is kept |

## What it looks like

![The Metrics tab of a service: a firing alert about slow answers, and four charts](images/metrics.png)

![The service map: invoices needs orders, orders needs its Postgres, with live health in every box](images/map.png)

*Top: the Metrics tab while I made `orders` slow on purpose. Below: the map while I crashed `orders`, and `invoices` alerted because it needs it. Real data, 24 December 2026.*

![The Create page: a choice of template, a name, optional Postgres and Valkey, and a list of what will be created](images/create.png)

![The launch page: seven steps from Check to Healthy, each with its real duration, 3 min 9 s in total](images/launch.png)
