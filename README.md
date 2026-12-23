# Launchpad

**A website where a developer launches a tested, scanned and signed service on Kubernetes from one form, without knowing Kubernetes.**

![The launch page: seven steps from Check to Healthy, each with its real duration, 3 min 9 s in total](docs/images/launch.png)

*A real launch, recorded on 24 December 2026. Every light on this page is a real step, and the page survives a refresh.*

You name the service and press Create. Launchpad makes a GitHub repo with starter code and tests. GitHub Actions tests, builds, scans and signs the image, and Argo CD deploys it. After that, every push to `main` is a release. The cluster itself refuses any image the pipeline didn't sign.

**Status: Phases 0 to 5 are finished, Phases 6 to 8 are not.** What is described here works and runs on my laptop. The rest is under [Not built yet](#not-built-yet).

| The form | The security scorecard |
|---|---|
| ![The Create page: a choice of template, a name, optional Postgres and Valkey, and a list of what will be created](docs/images/create.png) | ![The Security page: six checks for each running service, and how to close each gap](docs/images/security.png) |

![The Metrics tab of a service: a firing alert about slow answers, and four charts](docs/images/metrics.png)

![The service map: invoices needs orders, orders needs its Postgres, with live health in every box](docs/images/map.png)

*Top: the Metrics tab while I made `orders` slow on purpose. Below: the map while I crashed `orders`, and `invoices` alerted because it needs it. Real data, 24 December 2026.*

## How it works

```mermaid
flowchart TB
    subgraph L["1. Launchpad, on my laptop"]
        direction LR
        form([Form]) --> api[Website and API] --> db[(Postgres: state and jobs)] --> worker[Worker]
    end
    subgraph G["2. GitHub"]
        direction LR
        repo[Service repo] --> ci[Shared workflow: test, build, scan, SBOM, sign] --> reg[(Image registry)]
    end
    subgraph C["3. GitOps: a commit becomes a running service"]
        direction LR
        gitops[GitOps repo] --> argo[Argo CD] --> gate{Kyverno: signed and safe?}
        gate -->|yes| run[Service runs]
        gate -->|no| stop[Refused, the old version stays]
    end
    L -->|the worker creates the repo with starter code| G
    G -->|the worker checks the signature, then commits the image digest| C
```

- **Git is the only way in.** Launchpad can read the cluster but not change it. Every deploy is a commit to [launchpad-gitops](https://github.com/siddant-launchpad/launchpad-gitops).
- **A launch survives a crash.** It is a state machine in Postgres, and every step can safely run twice. After a crash the worker continues, and a launch that fails for good cleans up only what it made itself.
- **One shared workflow builds everything.** Services call it and can't drop its security steps. The cluster trusts only that workflow's signature. There is no signing key to steal.
- **Every service is watched from the start.** Alerts, a goal and a dashboard come with the shared chart. Logs and metrics are on the service's page, and Roll back is one button and one commit.
- **The gate is in the cluster,** not only in Launchpad. It also stops someone who goes around Launchpad.

Built with FastAPI, Postgres, React and TypeScript, GitHub Actions, Trivy, Syft, Cosign, Kyverno, Argo CD, Argo Rollouts, Prometheus, Loki, Grafana, Helm, Traefik and Terraform. All of it is free. [Exact versions](docs/versions.md).

## Results

Each number comes from a recorded run on my laptop. The raw output is linked.

| What I tested | Result |
|---|---|
| Launching a service, 10 times in a row | 10 of 10 healthy. Median 2 min 53 s, slowest 3 min 17 s ([output](docs/evidence/phase3/ten-launches.jsonl)) |
| 8 identical requests at once, and the worker killed in all 7 steps | One service, no duplicates, live after 192 s ([output](docs/evidence/phase2/identical-and-killed.txt)) |
| 16 pods offered to the cluster: 1 good, 15 bad | The good one accepted, all 15 bad ones refused ([output](docs/evidence/phase4/policies.txt)) |
| An unsigned image put into the GitOps repo by hand | Refused after 8 s. The old version answered 253 of 253 requests ([output](docs/evidence/phase4/bad-release.txt)) |
| A brand-new service with those rules on | Healthy after 3 min 9 s, all 6 security checks pass. One run ([output](docs/evidence/phase4/new-service.txt)) |
| A new release with those rules on | Healthy. 1435 of 1435 requests answered meanwhile ([output](docs/evidence/phase4/normal-release.txt)) |
| A brand-new service, and then a fault in the service it needs | It had its alerts, goal and dashboard without any setup. Its alert fired 107 s after the fault began ([output](docs/evidence/phase5/brand-new-service.txt)) |
| A release that fails under traffic | The canary check stopped it 58 s after half of the traffic went to it, and the old version is back in Git ([output](docs/evidence/phase5/canary-stops-bad-release.txt)) |
| A release with a fault nobody touched at first | Not seen by the canary. The alert fired 95 s after people started to use the broken page ([output](docs/evidence/phase5/rollback.txt)) |
| Rolling back through Git | 4 rollbacks to an older version took 95, 115, 147 and 148 s, most of it waiting for Argo CD to look at Git. No other request failed ([output](docs/evidence/phase5/rollback.txt)) |
| The eight alerts, each set off by a real fault | All eight fired. The slowest took 3.5 minutes ([output](docs/evidence/phase5/alerts.txt)) |
| A release that crashes | Stopped, and the old version put back in Git. 0 of 691 requests failed ([output](docs/evidence/phase2/release-bad.txt)) |

**What went wrong on the way:** the first launch from the website took 12 minutes and needed my help, because an image download stalled. One refused release blocked the next good one for 24 minutes, until I changed how Argo CD retries. Later, a service that had crashed was killed again by its own health check and came back minutes late. All three are fixed, and [PROGRESS.md](PROGRESS.md) has the details. The 10 launches were timed before the SBOM and the cluster's rules existed. The SBOM adds about 11 s to a build.

**Check it without my laptop.** The signature is public. This asks whether the running `orders` image was built by Launchpad's workflow. You only need Docker:

```bash
docker run --rm ghcr.io/sigstore/cosign/cosign:v3.1.7 verify ghcr.io/siddant-launchpad/orders@sha256:43076a4efde9b638707e230ebdb9738c7733856b4ee8e82f9ad8fcd13572eb87 --certificate-identity https://github.com/siddant-launchpad/launchpad/.github/workflows/service.yml@refs/heads/main --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

## Run it

**The tests** need Docker, Python 3.14, Node, Helm and Terraform, and no cluster:

```bash
make test
```

**The platform** shares the kind cluster of my first project, [Self-Heal](https://github.com/siddanthosalli99/Self-Heal), so that must run first (its README explains how). Then:

| Command | What it does |
|---|---|
| `make up` | Starts the cluster if it is stopped and hands Launchpad to Argo CD. Then open http://launchpad.localhost |
| `make status` | Apps, broken pods, free RAM and the website |
| `make policies` | Offers 16 good and bad pods to the running cluster. Nothing is created |
| `make grafana` | Opens Grafana with a dashboard for each service |
| `make stop` | Pauses the whole cluster, **including Self-Heal**. Data is kept |

**On another computer this is not enough.** You need your own GitHub organisation and GitHub App, your organisation's name in place of `siddant-launchpad` in both repos, and your own secrets: the ones in the GitOps repo are encrypted, and only my cluster can open them. I have not tested this from a clean clone yet. That is part of the last phase.

## Not built yet

| Phase | What is missing today |
|---|---|
| 6 | Self-healing: connecting any service to [Self-Heal](https://github.com/siddanthosalli99/Self-Heal) with one switch |
| 7 | A temporary live copy for every pull request |
| 8 | A public demo, end-to-end browser tests, a threat model, and a test from a clean clone |

## Honest limits

- **One laptop, one node, at most three services.** Nothing here shows how it behaves at scale.
- **No HTTPS,** because it never leaves the laptop. Sign-in works only at `launchpad.localhost`.
- **Two templates,** both Python: an API and a background worker.
- **A signature proves where an image comes from, not that its code is good.** The scan stops critical holes that have a fix, on the day of the build.
- **Whoever can change the GitOps repo or the shared workflow can change the rules.** A team should require a second person's review there.
- **Alerts show on the website, but nobody gets a message** until Phase 6.
- **If Kyverno is down, no new service pod starts.** Running ones stay up. I chose that on purpose.

## The API

Scripts can do what the website does. They use the API with the token in `~/.config/launchpad/api-header` (a file with one line, `Authorization: Bearer <token>`). It is documented at http://launchpad.localhost/api/docs.

Create a service. The answer is a run, which shows every step:

```bash
curl -H @$HOME/.config/launchpad/api-header -H 'Content-Type: application/json' -d '{"name": "hello", "template": "python-api"}' http://launchpad.localhost/api/services
```

Follow it:

```bash
curl -s -H @$HOME/.config/launchpad/api-header http://launchpad.localhost/api/services/hello
```

See what deleting it would do. The delete itself is the same address without `/deletion`, with `-X DELETE` and `{"confirm": "hello"}`:

```bash
curl -s -H @$HOME/.config/launchpad/api-header http://launchpad.localhost/api/services/hello/deletion
```

## More

- [docs/architecture.md](docs/architecture.md): the parts, a launch step by step, and who is trusted with what
- [docs/adr/](docs/adr/): eight decisions with their price, starting with [why not Backstage](docs/adr/0001-own-portal-instead-of-backstage.md)
- [PROGRESS.md](PROGRESS.md): what was done in each phase, the decisions, and what went wrong
- [docs/interview-notes.md](docs/interview-notes.md): the ideas in plain words, with questions and answers
- [docs/video-script.md](docs/video-script.md): the script of the demo video
- [docs/design.md](docs/design.md): the design of the website
- [docs/evidence/](docs/evidence/): the raw output behind the numbers
