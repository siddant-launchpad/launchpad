# Launchpad

An internal developer platform: a developer fills in one form and gets a tested, signed, monitored service running on Kubernetes, without knowing Kubernetes.

**Status: Phases 0 and 1 of 8 are done. Two starter templates build, get scanned and signed, and run in the cluster with canary releases, but each service is still set up by hand. The form, the website and self-healing don't exist yet.** See [PROGRESS.md](PROGRESS.md).

It runs on a laptop and shares the kind cluster of [Self-Heal](https://github.com/siddanthosalli99/Self-Heal). Everything it deploys is in [launchpad-gitops](https://github.com/siddant-launchpad/launchpad-gitops).

| Command | What it does |
|---|---|
| `make up` | Starts the shared cluster if needed and hands Launchpad to Argo CD |
| `make status` | Apps, broken pods, free RAM and the website |
| `make test` | Offline checks |
| `make stop` | Pauses the whole cluster, **including Self-Heal**. Data is kept |
