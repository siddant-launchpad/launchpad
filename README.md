# Launchpad

**Name a service, press Create, and get it tested, scanned, signed and running on Kubernetes, without knowing Kubernetes.**

### [▶ Try the live demo](https://siddant-launchpad.github.io/launchpad/)

One minute, on a phone too. It is the real website with data recorded on the real system. Nothing to install, and nothing in it is live.

![The form, then the launch: seven steps light up from Check to Healthy, 2 min 31 s in total](docs/images/launch.gif)

*A real launch from 24 December 2026, replayed 8 times faster in the demo. Only the name was typed for this picture.*

**[Watch the video](https://youtu.be/jIGNHfFhl0s)**: from the form to a live service, an unsigned image refused, and a broken service repaired. No voice, only captions.

## What you get

- **A new service from one form:** a GitHub repo with starter code and tests, a pipeline, an address, alerts and a dashboard. After that, every push to `main` is a release.
- **A cluster that refuses any image the pipeline didn't sign,** also when someone goes around Launchpad.
- **A temporary copy of every pull request,** and a Roll back button.
- **Repair, if you want it:** one switch lets my first project, [Self-Heal](https://github.com/siddanthosalli99/Self-Heal), fix the service when it breaks.

| The security scorecard | A repair: `orders` is fixed, and `invoices`, which only needs it, is left alone |
|---|---|
| ![The Security page: six checks for each running service, and how to close each gap](docs/images/security.png) | ![Two incidents at the same time. orders: alert, restart, verified. invoices: the cause is orders, so it is left alone, and it is well again once orders works](docs/images/incident.png) |

## Results

Each number comes from a recorded run on my laptop, with the raw output linked.

| What I tested | Result |
|---|---|
| Launching a service, 10 times in a row | 10 of 10 healthy. Median 2 min 53 s, slowest 3 min 17 s ([output](docs/evidence/phase3/ten-launches.jsonl)) |
| 8 identical requests at once, and the worker killed in all 7 steps | One service, no duplicates, live after 192 s ([output](docs/evidence/phase2/identical-and-killed.txt)) |
| 16 pods offered to the cluster: 1 good, 15 bad | The good one accepted, all 15 bad ones refused ([output](docs/evidence/phase4/policies.txt)) |
| An unsigned image put into the GitOps repo by hand | Refused after 8 s. The old version answered 253 of 253 requests ([output](docs/evidence/phase4/bad-release.txt)) |
| Healing: 10 faults written down first, three runs each | 27 of 30 right, against 3 of 10 before I improved the healer (one run each). 1 of 2 on faults it had never seen ([score and misses](docs/results.md#healing)) |

**[All results, and what went wrong](docs/results.md)**, with a command that checks a signature without my laptop.

## Try it on your computer

**With only Docker (and `make`).** The website, API, worker and database are real. GitHub, the cluster and the healer are **simulated**: no repo is made, nothing is deployed, and every page says so.

```bash
make try
```

Then open http://localhost:8020. The first time it downloads the base images and builds: 31 s on a GitHub runner that had nothing cached ([output](docs/evidence/phase9/make-try-on-github.txt)), longer on a slow connection. `make try-stop` removes it.

**The tests** need Docker, Python 3.14, Node, Helm and Terraform, and no cluster: `make test`. [CONTRIBUTING.md](CONTRIBUTING.md) has the rest.

**A full install is real work, and nobody has done it on a second computer.** It needs:

- a Linux machine that can spare about 6 GB of RAM ([measured](docs/evidence/phase8/memory.txt): 5.8 GiB)
- the running cluster of [Self-Heal](https://github.com/siddanthosalli99/Self-Heal), which brings Argo CD, Prometheus and the rest
- your own GitHub organisation and GitHub App
- your own copy of [launchpad-gitops](https://github.com/siddant-launchpad/launchpad-gitops), your organisation's name in place of `siddant-launchpad` in both repos, and new secrets: only my cluster can open the ones in there

Then `make up` starts it, `make status` shows how it is, and `make stop` pauses the whole cluster, **including Self-Heal**. From a clean clone I tested `make test`, and `make up` on my own running cluster ([output](docs/evidence/phase8/clean-clone.txt)), but never an empty cluster.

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
- **A launch survives a crash.** It is a state machine in Postgres, and every step can safely run twice. A launch that fails for good removes only what it made itself.
- **One shared workflow builds everything.** Services can't drop its security steps, and the cluster trusts only its signature. There is no signing key to steal.
- **The healer gets rights in one namespace at a time,** and only while a service is protected. The rules are in the [healing contract](docs/healing-contract.md).

Built with FastAPI, Postgres, React, GitHub Actions, Trivy, Syft, Cosign, Kyverno, Argo CD, Argo Rollouts, Prometheus, Loki, Helm, Traefik and Terraform. All of it is free. [Exact versions](docs/versions.md).

## Not done yet

- **Running on AWS.** The code is tested without AWS, but nothing is deployed there ([details](docs/aws.md)).
- **One healer instead of two.** Self-Heal's demo and Launchpad's services each have their own. In Launchpad's, the AI adviser is off and fixed rules decide. Self-Heal's used to restart a healthy neighbour ([seen on 24 December](docs/evidence/phase6/self-heal-merged.txt)), [fixed the same day](https://github.com/siddanthosalli99/Self-Heal/pull/2) and checked with one live run for each of two faults.
- **Setting it all up on a second computer.**

## Limitations

- **One laptop, one node, at most three services.** Nothing here shows how it behaves at scale. No HTTPS there.
- **Two templates,** both Python: an API and a background worker.
- **A signature proves where an image comes from, not that its code is good.** The scan stops critical holes that have a fix, on the day of the build.
- **Whoever can change the GitOps repo or the shared workflow can change the rules.** A team should require a second person's review there.
- **Healing is not instant and not complete.** It waits for an alert and can't repair a database. I wrote all the test faults myself.
- **Nobody gets a message.** Alerts and the healer's questions show only on the website.
- **If Kyverno is down, no new service pod starts.** Running ones stay up. I chose that on purpose.

## More

- [docs/architecture.md](docs/architecture.md): the parts, a launch step by step, and who is trusted with what
- [docs/adr/](docs/adr/): ten decisions with their price, starting with [why not Backstage](docs/adr/0001-own-portal-instead-of-backstage.md)
- [docs/threat-model.md](docs/threat-model.md): what an attacker could do with a stolen session, a bad repo or a poisoned log line
- [docs/api.md](docs/api.md): doing the same from a script
- [docs/aws.md](docs/aws.md), [docs/design.md](docs/design.md), [docs/evidence/](docs/evidence/) and the [changelog](CHANGELOG.md)

## License

[MIT](LICENSE)
