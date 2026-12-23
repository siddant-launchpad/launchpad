# Progress

## Phase 1: golden templates (in progress, started 2026-12-23)

### Done, tested on the laptop only
- `templates/`: Python API and worker. `templates/render.sh` turns one into a service.
- `charts/service`: one chart for both kinds. Strict server-side dry run passes. The canary queries were run against live Prometheus: no traffic counts as healthy.
- `.github/workflows/service.yml`: the shared build. Not run yet.
- Both images tested with real Postgres and Valkey containers, as non-root with a read-only disk: visits are stored, jobs run, a job held by a killed worker runs again after the restart, a memory leak is killed after 29 s, and the worker answers 503 quickly while Valkey is down. About 51-55 MiB each when idle.

### Not done
Phase 1's "Done when": copy each template into a real repo, then build, scan, sign and run it in the cluster. Also test a bad release and count failed requests during a release.

### Decisions
- **One namespace per service, `svc-<name>`,** with a network fence: no access to the rest of the cluster, the Kubernetes API or the home network.
- **Shared files are stored once** (`templates/shared`) and copied into every service.
- **Faults need a token, end by themselves (10 minutes at most) and are not logged,** so the healing AI can't read the answer.
- **Jobs run at least once.** Unfinished jobs go back in the queue when a worker starts, so `handle()` must be safe to repeat.
- **The canary only sees real traffic.** A broken version that gets no requests passes. A version that never becomes ready is rolled back after 3 minutes.

### Problems and how they were solved
- **The scanner trusted the service's own files.** Trivy and its action read `.trivyignore` and other files from the folder they run in, so a service repo could have hidden findings or run code in the signing job. The code is now checked out into a subfolder.
- The memory leak test did not kill the container at first. Docker allowed swap on top of the limit, and Kubernetes doesn't. Repeated without swap.

## Session 1: 2026-12-23 (Phase 0: finished)

### Done
- Section 3 of `CLAUDE.md` checked against the Self-Heal code and the live cluster: still true. All 13 Self-Heal apps Synced and Healthy.
- Resting use recorded in `docs/evidence/phase0/baseline.txt`: the cluster node uses about 4.3 GiB of RAM and 53-86% of one CPU core. The laptop had 4.8 GB available.
- The `siddant-launchpad` organisation exists (free plan).
- Both repos created with Terraform (6 resources, no drift afterwards) and pushed. `main` can't be deleted or force-pushed. Actions are off in `launchpad-gitops`, and `launchpad` accepts only actions pinned by SHA.
- Argo CD runs Gateway API, Traefik and the test page.
- GitHub App `launchpad-siddant` (App ID 6358917) created and installed. It can write to `launchpad-gitops` and is refused on `launchpad` (`docs/evidence/phase0/github-app.txt`). Its key is in `~/.config/launchpad/github-app.pem`, outside the repo.

### Proof (raw output in `docs/evidence/phase0/`)
- **A commit changed the page on http://launchpad.localhost after 62 s** (one run). Argo CD checks Git about once a minute.
- **All 13 Self-Heal apps are still Synced and Healthy**, and its demo app serves traffic with no errors.
- First `make up`: 56 s. Second: under 1 s, nothing changed.
- The page opens from the laptop (`curl` and browser). It is blocked through the laptop's Wi-Fi address and from other pods.
- RAM: Traefik 31 MiB, test page 13 MiB. 5.0 GB still available.

### Early checks: all five pass live
Details in `docs/evidence/phase0/early-checks.md`. The two that shape later work:
- New images are public without a manual step, but only because the organisation allows Public packages.
- The Kyverno policy must check the shared workflow's identity **and** the calling repository.

### Tested later the same day (`stop-and-wifi.txt`)
- `make stop`, then `make up`: all 17 apps healthy again when checked 8 minutes later, no data lost.
- A phone on the same Wi-Fi can't open Launchpad: its attempts reach the node and get no answer.

### Left over
- `launchpad-check` is archived. It and its two test images can be deleted by hand.

### Next
Phase 1: golden templates.

### Decisions
- **An Argo CD project fences Launchpad in:** its Applications can't deploy into Self-Heal's namespaces by accident.
- **The GitHub App is installed on `launchpad-gitops` only, plus the repos it creates.** It can't touch `launchpad`, so a stolen App key can't change the workflow that signs images.
- **Terraform uses the `gh` login.** No token is stored.
- **Port 443 is reserved but serves nothing yet.** Browsers treat `*.localhost` as secure without HTTPS.
- **`make stop` pauses Self-Heal too,** because both share one node.

### Problems and how they were solved
- kind publishes ports 80 and 443 on every network interface, so anyone on the same Wi-Fi could have opened Launchpad. A NetworkPolicy accepts only the kind network (172.18.0.0/16). Tested from the laptop's own Wi-Fi address and from another pod: both time out.
- Traefik's CRD chart is behind Traefik itself (Gateway API 1.5.1, needs 1.7.0): the official file is used.
- Terraform's provider download timed out twice (flaky network). Retrying worked.

- **One request failed while the test page's pod was replaced.** Likely cause: the old pod stops before Traefik has dropped its address. Not fixed here, because this page is temporary. The shared chart in Phase 1 needs a short wait before shutdown (`preStop`), measured the same way.
- Two Self-Heal budget alerts were firing after the install. Not caused by it: they started at 13:50, before anything was deployed, after that morning's fault tests (`slo-alerts.txt`).

### To decide later
- **Phase 2 needs one change in Self-Heal:** its `platform/argocd/values.yaml` sets `applicationSet: { replicas: 0 }`. Launchpad's design needs 1. Ask first.
- **RAM is the main risk.** About 1.8 GB is left above the 3 GB floor for Postgres, the API, the worker, Kyverno and three demo services.
