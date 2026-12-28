# Contributing

Thank you for looking. Launchpad has one maintainer, so small and clear beats big. For anything larger than a fix, open an issue first.

## See it run

```bash
make try
```

This needs only Docker and `make`. It is the real website, API, worker and database, with GitHub and the cluster simulated. After a change, run it again. `make try-stop` removes it.

## Test it

| Command | Checks | Needs |
|---|---|---|
| `make backend` | API and worker, also when the worker is killed at any point | Docker, Python 3.14 |
| `make web` | Website: types, tests, build | Node 24 |
| `make templates` | The two starter services | Python 3.14 |
| `make chart` | The Helm chart of every service | Helm |
| `make e2e` | The main journey and the public demo in a real browser | the first two, and once: `cd e2e && npm ci && npx playwright install chromium` |
| `make test` | All of these except `make e2e`, and Terraform | all of them, and Terraform |

None of them touches a cluster or your GitHub account. Stop `make try` before `make e2e`: both use port 8020. GitHub runs the same checks on every pull request.

`make up`, `make policies` and the `cloud-` commands work on a real cluster or on AWS. You don't need them.

## Where things are

| Folder | What |
|---|---|
| `web/` | React website. `src/demo*` and `src/pages/tour.tsx` are only in the public demo |
| `backend/api`, `backend/worker`, `backend/core` | The API, the worker that does the work, and what both share |
| `backend/tests/pretend.py` | The simulated GitHub, registry, cluster and healer |
| `charts/service` | The one chart behind every service |
| `templates/` | What a new service starts with |
| `docs/` | [Architecture](docs/architecture.md), [decisions](docs/adr/), [results](docs/results.md) and the raw output behind them |

## Rules

- **A bug fix comes with a test** that fails without it.
- **Never invent a number.** Every result in the docs links to raw output in `docs/evidence/`, and failures stay in. Don't edit that output.
- **Recorded or simulated data says so** on the page.
- **Git is the only way into the cluster.** A change that lets Launchpad write to it directly won't be merged.
- **No secrets,** also not in tests or logs.
- **Pin what you add:** actions by commit, images by digest, packages by version.
- Each page keeps a Lighthouse accessibility score of 100, works on a phone and with a keyboard, and never shows a status by colour alone.

## A security problem

Please don't describe it in public. Open an issue that only asks for a private way to report it.
