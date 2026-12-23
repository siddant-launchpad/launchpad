# Launchpad

An internal developer platform: a developer fills in one form and gets a tested, signed, monitored service running on Kubernetes, without knowing Kubernetes.

**Status: Phases 0 and 1 of 8 are done, Phase 2 is being finished. One API request creates a repo from a template, follows its build, checks the signature and deploys it, and new builds are released automatically. The website, enforced signatures and self-healing don't exist yet.** See [PROGRESS.md](PROGRESS.md).

It runs on a laptop and shares the kind cluster of [Self-Heal](https://github.com/siddanthosalli99/Self-Heal). Everything it deploys is in [launchpad-gitops](https://github.com/siddant-launchpad/launchpad-gitops).

| Command | What it does |
|---|---|
| `make up` | Starts the shared cluster if needed and hands Launchpad to Argo CD |
| `make status` | Apps, broken pods, free RAM and the website |
| `make test` | Offline checks. The backend's tests start a small Postgres in Docker |
| `make stop` | Pauses the whole cluster, **including Self-Heal**. Data is kept |

## The API

Until the website exists, use the API with the token in `~/.config/launchpad/api-header` (a file with one line, `Authorization: Bearer <token>`). It is documented at http://launchpad.localhost/api/docs.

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
