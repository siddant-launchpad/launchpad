# Architecture

How Launchpad works today (Phases 0 to 4). Why it is built this way is in [adr/](adr/), one short file per decision.

## The parts

| Part | Job | What it may do |
|---|---|---|
| Website and API (`web/`, `backend/api`) | Shows everything, checks who may do what, saves requests | Its own database. No access to the cluster, none to GitHub's repos |
| Worker (`backend/worker`) | Does the work: repos, commits, checks, health | GitHub through the GitHub App. In the cluster only `get`, and only namespaces, Applications and Rollouts |
| Postgres | State of every service and run, the job queue, sessions, the activity log | Reached only by the API and the worker |
| Shared workflow (`.github/workflows/service.yml`) | Tests, builds, scans, pushes, lists the packages, signs | Runs on GitHub, called by each service's repo |
| [launchpad-gitops](https://github.com/siddant-launchpad/launchpad-gitops) | What should run in the cluster | Written by the worker and by me |
| Argo CD, Argo Rollouts | Make the cluster match that repo, step by step | Launchpad's project can't deploy into Self-Heal's namespaces |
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

The limit of this: a broken version that gets no traffic isn't noticed.

## One service in the cluster

Each service has its own namespace `svc-<name>` with a Rollout, a Service, a route (API only), limits, health checks, and a Postgres or Valkey if asked for. All of it comes from one shared chart, [charts/service](../charts/service). Each service pins the chart to a commit, so a change to the chart doesn't release every service at once.

A network fence keeps it apart. It can reach the internet and the public port of other services. It can't reach their databases, the Kubernetes API, the rest of the cluster or my home network.

## Who is trusted with what

| If someone takes over... | They can | They can't |
|---|---|---|
| a service's repo | Ship bad code for that service, properly signed | Skip the scan, change the rules, publish another service's image |
| the GitHub App's key | Write to `launchpad-gitops`, and so change what runs **and the rules**. Write to, archive or delete the service repos | Change the workflow that signs images: the App has no access to `launchpad` |
| the worker's pod | Everything the App's key can, because the key is in that pod | Talk to the cluster directly, except to read three kinds of objects |
| my GitHub account | Everything | |

A fuller threat model is part of Phase 8.
