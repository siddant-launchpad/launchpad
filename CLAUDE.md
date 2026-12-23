# Project: Launchpad, an internal developer platform

This file is the full brief. Read it completely before doing anything and treat it as the source of truth. If I give a later instruction that conflicts with it, follow the later instruction and update this file.

---

## 0. Rules that always apply

1. **Zero spending.** My only expense is Claude Pro. Use only open-source software and free tiers that need no payment. If something could cost even a few cents, stop, explain the cost and offer a free alternative.
2. **Local only.** Everything runs on my laptop. Do not create AWS or other cloud resources. GitHub (free) is the one hosted service the platform depends on.
3. **Every button does something real.** No fake progress bars, mock data or dead controls in the real app. Sample data is allowed only in the public demo (Phase 8), clearly labelled.
4. **Never invent results.** Every number in the README comes from a recorded run. Failures are reported too.
5. **No secrets in Git, logs, URLs or output.** Repos are public.
6. **Ask me first** before: pushing to GitHub for the first time, creating or deleting any GitHub repo outside the normal "Create service" flow, deleting a cluster or volume, or changing anything in the Self-Heal repo.
7. **A phase is finished when its "Done when" is proven on the running system**, not when unit tests pass. Unfinished means unfinished: say so.

---

## 1. About me

- DevOps student in India, building a portfolio for fresher DevOps, platform, SRE and cloud roles.
- I know Docker, GitHub Actions, AWS basics and some Kubernetes, and a little React.
- This is my second project. The first is **Self-Heal**, at `/home/siddant/Desktop/Self-Heal` (GitHub: `siddanthosalli99/Self-Heal`).
- There is no deadline. Quality matters more than speed. **Do not simplify the website to save time.**
- I will study the details after the build, so write notes I can learn from (Section 10).

**Laptop:** Ubuntu 26.04 LTS, Intel i5 13th-gen HX, 16 GB RAM. Ubuntu 26.04 is new: if a vendor's apt repo doesn't support it, use the official standalone binary and verify its checksum.

---

## 2. What we are building

A website where a developer launches and runs a service without knowing Kubernetes.

1. Riya opens the website, picks "Python API", names it `orders` and clicks **Create**.
2. Launchpad creates a GitHub repo with starter code, tests, a Dockerfile and a pipeline.
3. GitHub Actions tests, builds, scans and signs the image.
4. Argo CD deploys it. The cluster refuses images that aren't signed by our pipeline.
5. `orders` appears on the website with its health, version, link, logs, metrics and alerts.
6. Each pull request gets its own temporary live copy, removed when the pull request closes.
7. If a release is bad, it rolls back. If the service breaks later, Self-Heal can repair it.

Interview line: *"I built a website where developers launch a secure, monitored service from one form, and any service can opt in to self-healing with one switch."*

**Balance:** the platform is the main work. The website must look excellent, but it should never hide a weak platform underneath. Get "Create service" working end to end before polishing pages.

**Service types:** start with two templates, **API** and **background worker**. Website and scheduled-job templates are extensions.

---

## 3. What already exists in Self-Heal

Checked on 2026-12-23. Confirm it is still true in Phase 0. Read the repo, but don't change it without asking.

- kind cluster `self-heal`, context `kind-self-heal`, one node. Host ports 80 and 443 are already mapped to the node.
- Already running: Argo CD, Argo Rollouts, Sealed Secrets, kube-prometheus-stack, Loki, Alloy, Sloth, the runbook engine (namespace `remediation`) and the AI triage agent.
- The full Self-Heal platform uses about 4 GB of RAM.
- Tool and chart versions are pinned in its `docs/versions.md`. Match them where we share a tool.

**Launchpad shares this cluster and its monitoring.** Do not create a second cluster or install second copies of these tools.

**Ownership:** each cluster resource is managed by exactly one Argo CD Application. Self-Heal's Applications stay in its repo. Launchpad has its own root Application in its own GitOps repo. If a shared tool needs a changed setting (for example the ApplicationSet controller), propose the change to me first.

**The healer is hardcoded to its demo app.** This is the work for Phase 6:

| Where | Limit today |
|---|---|
| `remediation/engine/ops.py`, `triage-agent/tools/evidence.py` | `NS = "demo"` |
| `remediation/runbooks/*.yaml` | `targets: [frontend, api, worker]` |
| `ops.py` | Only controls Argo **Rollouts**, not Deployments |
| `engine.py` `check()` | Accepts only alert names that start with `Demo` |
| `ops.py` `requeue_stuck()` | One fixed Valkey and fixed queue names (`processing`, `jobs`) |
| `charts/runbook-engine` | Permissions only in namespace `demo` |
| Cooldown, busy list, history | Keyed by service name only, so equal names in two namespaces would clash |
| `rules.yaml` | Looks at one alert at a time, so it can restart a healthy frontend when only the API is broken |

---

## 4. Architecture

```
Browser -> Traefik -> Website (React)
                   -> Launchpad API (FastAPI) -> Postgres (state, job queue, audit log)
                                                    |
                                              Launchpad worker
                                               |            |
                             GitHub: service repos       GitOps repo
                               test, build, scan, sign        |
                                       |                   Argo CD
                                     GHCR                     |
                                       +------> Kyverno check -> Argo Rollouts -> service
                                                                                    |
                             Website <- incidents <- Self-Heal <- alerts <- Prometheus, Loki
```

### Key design decisions (keep these, and explain them in the notes)

- **Git is the only way to change the cluster.** The Launchpad API has read-only cluster access. Every change (create, deploy, roll back, healing level) is a commit to the GitOps repo.
- **GitOps commits are made by Launchpad, not by service repos.** Service repos get no write access to the GitOps repo. The worker sees a successful `main` build, checks the image signature, then commits the image **digest**.
- **One shared, reusable GitHub workflow** builds every service. Service repos only call it, so the security steps can't be quietly dropped, and Kyverno only needs to trust one signing identity.
- **Polling, not webhooks.** GitHub can't reach my laptop and we won't use a tunnel. Use conditional requests and backoff to respect rate limits.
- **Creating a service is a saved, resumable workflow.** See Phase 2.
- **Services are Argo Rollouts from day one**, so they get canary releases and work with the healer.
- **Our own portal, not Backstage.** Lighter on 16 GB and easier for me to explain. Record the trade-off honestly in an ADR, including what Backstage does better.

### Avoiding a fight between Argo CD and the healer

- **Restarts:** the healer sets `spec.restartAt` on the Rollout. Argo CD ignores that field.
- **Scaling:** Argo CD ignores `spec.replicas`. The healer stays within each service's own limits.
- **Rollbacks:** a bad canary is aborted by Argo Rollouts. Any other rollback goes through Git.
- Do **not** use the `RespectIgnoreDifferences` sync option without testing it. In Self-Heal it made Argo CD report "synced" while it kept old images.

---

## 5. Tech stack (all free)

| Area | Choice |
|---|---|
| Website | React, TypeScript (strict), Vite, Tailwind CSS, Radix UI or shadcn/ui, TanStack Query and Router |
| Website extras | Motion (animation), cmdk (command palette), React Flow (service map), a light chart library |
| Backend | Python, FastAPI, SQLAlchemy, Alembic, Pydantic. API and worker are separate processes from one codebase |
| State and jobs | Postgres (official image). Job queue in Postgres using `FOR UPDATE SKIP LOCKED`, no extra broker |
| Live updates | Server-Sent Events |
| Login and GitHub access | One GitHub App in a free GitHub organisation |
| Cluster | The existing kind cluster |
| Routing | Traefik with Gateway API (ingress-nginx is retired, don't use it). Hostnames under `*.localhost` |
| Packaging | Docker (multi-stage, non-root), Helm |
| CI and registry | GitHub Actions (public repos, standard runners only), GHCR |
| Security | Trivy (scan), Syft (SBOM), Cosign keyless (sign), Kyverno (enforce) |
| Delivery | Argo CD ApplicationSets, Argo Rollouts |
| Monitoring | The existing Prometheus, Grafana, Loki and Alloy |
| Secrets | Sealed Secrets |
| GitHub setup | Terraform with the GitHub provider, local state, gitignored |
| Tests | pytest, Vitest, Playwright |

**Error-minimising rules**
- Read the current official docs before using a tool. Don't rely on memory for versions, API fields or free-tier limits.
- Pin every version. Pin GitHub Actions by full commit SHA and images by digest. Record them in `docs/versions.md`.
- Prefer official charts and images. Don't use the Bitnami catalogue (the Sealed Secrets project's own chart is fine).
- Add one component at a time and prove it works before the next.

**Check these early, before designing around them:**
1. The GitHub App can create repos in the organisation and commit workflow files, with the fewest permissions possible.
2. How new GHCR packages get their visibility. If they start private, the cluster and Kyverno need read-only pull credentials (Sealed Secret).
3. Which identity Cosign's certificate contains when a **reusable** workflow signs. The Kyverno policy must match exactly that.
4. The GitHub login callback works with our `localhost` address.
5. `*.localhost` resolves in the browser and in `curl`.

---

## 6. Repositories

In a free GitHub organisation that I create by hand:

| Repo | Contents |
|---|---|
| `launchpad` | Website, backend, templates, shared chart, reusable workflow, Terraform, docs |
| `launchpad-gitops` | Everything Argo CD deploys: Launchpad itself, one folder per service, and healing settings for apps Launchpad didn't create |
| `<service>` | Created by Launchpad, one per service |

```
launchpad/
├── CLAUDE.md, PROGRESS.md, README.md, Makefile
├── web/                      # React website
├── backend/
│   ├── api/  worker/  core/  migrations/  tests/
├── templates/
│   ├── shared/                # files every service gets
│   ├── python-api/  python-worker/
├── charts/service/           # one shared Helm chart for every service
├── infra/github/             # Terraform for the organisation's fixed repos
├── e2e/                      # Playwright
├── docs/
│   ├── architecture.md  design.md  versions.md  results.md
│   ├── healing-contract.md  interview-notes.md
│   ├── adr/                  # one short file per important decision
│   └── evidence/             # raw output behind every published number
└── .github/workflows/        # CI for Launchpad + the reusable service workflow
```

Terraform manages only the two fixed repos and their rules. Launchpad owns the service repos. Never let both manage the same repo.

---

## 7. Website

The website is the first thing an interviewer sees. It should look like a polished commercial product, not an admin template.

**Before building pages:** ask me for my inspiration screenshots, then write `docs/design.md` (colours, type, spacing, components, motion) and design the three main screens: **Create service**, **My services** and **Service page**. Show me and wait for my approval. Take ideas from other products, but don't copy their layouts, logos or brand.

**Direction:** calm, precise "mission control". One distinctive accent colour, strong typography and generous spacing. Avoid the generic look of purple gradients, glass cards and emoji icons. The signature moment is the **launch sequence**: after clicking Create, each real step (repo, test, build, scan, sign, deploy, healthy) lights up live with its logs and duration.

| Page | What it does |
|---|---|
| **Create service** | Template gallery, short form with instant validation, optional Postgres or Valkey, preview of what will be created, then the live launch sequence |
| **My services** | Search and filter, with health, version, owner, protection level and last deploy |
| **Service page** | Overview, deployments with rollback, logs, metrics, previews, security, settings |
| **Service map** | Which services depend on which, with live health |
| **Previews** | Temporary environments with link, status and time left |
| **Security scorecard** | Signed, scanned, SBOM, limits, probes, with a plain explanation of how to fix each gap |
| **Incidents** | Timeline from fault to alert to diagnosis to fix to verified |
| **Activity** | Audit log of who did what |

**Quality bar**
- Dark theme by default, plus light. Desktop first, but usable on a phone.
- `Ctrl+K` command palette and full keyboard use.
- Designed loading, empty, error and offline states for every page. Errors say what happened and what to do next.
- WCAG AA contrast, visible focus, and reduced-motion support. Never show status by colour alone.
- Risky actions show exactly what will change and ask for confirmation.
- No layout jumps. Lighthouse accessibility score of 95 or more.
- Check real screenshots at desktop and phone width before calling a page done.

**Roles:** *viewer* (read), *developer* (create, and manage own services), *admin* (everything). The backend enforces roles; hiding a button is not security.

---

## 8. Phases

### Phase 0: Foundation
**Stack:** kind (existing), Traefik, Gateway API, Argo CD, Terraform
- Read Self-Heal and confirm Section 3. Record RAM and CPU use at rest.
- Run the five early checks in Section 5 and write down the results.
- Guide me through the manual steps: organisation, GitHub App, credentials.
- Create both repos with Terraform. Add Launchpad's root Application, and Traefik on ports 80 and 443.
- Makefile: `make up`, `make status`, `make test`, `make stop`. `make up` must be safe to run twice and must not break Self-Heal.

**Done when:** a commit to `launchpad-gitops` puts a test page on `http://launchpad.localhost`, and every Self-Heal app is still healthy.

### Phase 1: Golden templates
**Stack:** FastAPI, Docker, Helm, Argo Rollouts, GitHub Actions, Trivy, Cosign
- API and worker templates with tests, `/healthz`, `/readyz`, `/metrics`, JSON logs and a non-root image. Reuse good ideas from Self-Heal's `app/`.
- One shared chart: Rollout with canary, Service, route, resource limits, probes, network policy, optional Postgres and Valkey.
- The canary check must treat "no traffic yet" (0/0, NaN) as healthy. Self-Heal had this bug.
- Reusable workflow: lint, test, build, scan (fail on fixable critical vulnerabilities), push, then sign the digest. Phase 2 checks this signature and Phase 3 shows these steps.
- Fault switches for testing: memory leak, latency, errors, crash, stuck worker. Protected by a token, and they switch themselves off after a time limit.

**Done when:** copying each template by hand gives a service that builds, passes the scan, is signed and runs in the cluster.

### Phase 2: Create-service engine (the heart of the project)
**Stack:** FastAPI, Postgres, GitHub App, Argo CD ApplicationSets
- One API request creates the repo, starter code and GitOps entry, then follows the build until the service is healthy.
- The workflow is a state machine saved in Postgres. Every step is **idempotent**, has a timeout, retries with backoff and records its result.
- If Launchpad is killed midway, it continues after restart without creating duplicates.
- If a step fails for good, it cleans up only what that run created, and says what is left. Never touch a repo that existed before.
- Strict name rules, reserved names, clash checks, a limit on the number of services, and safe handling of all input.
- Safe delete: typed confirmation, archive the repo by default, and explain what happens to data.

**Done when:** one API call takes a service from nothing to healthy; killing the worker at **every** step still ends in success or a clean undo; and two identical requests create one service.

### Phase 3: Website
**Stack:** React, TypeScript, Tailwind, Server-Sent Events, GitHub login
- Design first (Section 7) and wait for my approval.
- Login, roles, Create service with the live launch sequence, My services, Service page and Activity.
- Secure sessions: HttpOnly cookies, CSRF protection, no tokens in the browser's storage.

**Done when:** I can log in, create a service from the form, watch real progress, refresh the page midway without losing it, and open the running service.

### Phase 4: Supply-chain security
**Stack:** Syft, Cosign, Kyverno
- Scanning and signing already exist from Phase 1. Add an SBOM, attached to the image digest.
- Kyverno policies for service namespaces only: signed by our workflow, digest used, non-root, limits set, no privileged pods. Start in audit mode, then enforce. Never lock out system namespaces.
- Security scorecard page.

**Done when:** a normal service deploys, and these are all blocked with a clear message: an unsigned image, an image signed by someone else, and a privileged pod.

### Checkpoint: portfolio ready (after Phase 4)
- Write a short README (what it is, diagram, screenshots, how to run it, honest limitations) and a script for a short video: create a service from the form, then block an unsigned image.
- Say plainly which phases are not built yet.

**Done when:** I can send the repo link with a job application while the remaining phases are being built.

### Phase 5: Observability and rollback
**Stack:** Prometheus, Grafana, Loki
- Every new service automatically gets a dashboard, alerts and one SLO, all from the shared chart.
- Logs and metrics on the service page, through the backend, limited to that service.
- Alert names and labels follow the healing contract (Section 9), so Phase 6 needs no renaming.
- Service map, built from the dependencies each service declares (`depends-on`, Section 9).
- Rollback button: shows what will change, commits the previous digest and follows it until healthy.

**Done when:** a brand-new service has working alerts with no manual setup; a bad release is stopped by the canary check; and Rollback restores the previous version through Git.

### Phase 6: Self-healing for any service
**Stack:** Self-Heal, with changes on a branch in its repo (ask me first)
- Before starting, check that Self-Heal passes its own live latency and error tests.
- Build Section 9: contract, three levels, discovery, readiness check, Test protection and Incidents.
- **Measure in this order:**
  1. Write 10 failure scenarios and the expected result for each **before** testing.
  2. Baseline: enable healing with only the minimum changes needed to connect. Record how many it heals, unnoticed failures and wrong actions. Don't tune first.
  3. Improve the healer, then run the same 10 again, three runs each.
  4. Keep two more scenarios unseen until the end, to check that we didn't just fit the test.
- Include: a broken API with a healthy frontend (the frontend must not be restarted), a service that did not opt in (must not be touched), and two services failing at once.
- Hide fault names and other hints from everything the AI can read.
- Run a control with healing off.

**Done when:** a service the healer has never seen is protected with one switch, broken and healed live; opted-out services are never touched; and the before and after scores, including failures, are in `docs/results.md`. Self-Heal's own demo must still work.

### Phase 7: Preview environments
**Stack:** Argo CD pull request generator, Traefik
- Each pull request gets its own namespace, link and test data, plus a comment on the pull request.
- Removed when the pull request closes, or after 24 hours. At most two at a time, to protect RAM.
- No previews for pull requests from forks. Previews never get real secrets.

**Done when:** opening a pull request gives a working link, and closing it removes everything.

### Phase 8: Launch
**Stack:** GitHub Pages, Playwright
- Public read-only demo built from recorded real data, with a visible "Demo with sample data" label. It must not contact my laptop or contain secrets.
- End-to-end tests for the main journey.
- README: what it is, diagram, screenshots, results, how to run it, honest limitations.
- Threat model (one page): what an attacker could do with a stolen session, a malicious service repo or a poisoned log line.
- Script for a 2 to 3 minute video: create a service, open a preview, block an unsigned image, break it, watch it heal.
- Final check from a clean clone, using only the README.

**Done when:** a stranger can understand the project in one minute from the README and the demo link.

**If I ask to cut scope:** first preview environments (Phase 7), then the service map, then the light theme. **Never cut** Phase 2 reliability, Phase 4 or Phase 6.

---

## 9. Healing contract

Write this in `docs/healing-contract.md` before the code. It works for any app, not only services made by Launchpad.

**Opt-in by label** (or by enrolment file for apps Launchpad didn't create). The one-click switch on the website changes the level through a Git commit. Use a consistent prefix, for example:

```yaml
labels:
  selfheal.launchpad/enabled: "true"
  selfheal.launchpad/service: orders
  selfheal.launchpad/kind: api          # api | worker
annotations:
  selfheal.launchpad/level: ask         # watch | ask | auto
  selfheal.launchpad/runbooks: restart-service,scale-up
  selfheal.launchpad/max-replicas: "3"
  selfheal.launchpad/depends-on: payments
```

**Where the settings live:** always in `launchpad-gitops`.
- Services made by Launchpad: labels and annotations in the service's own folder, as above.
- Apps Launchpad didn't create: one enrolment file per app, holding the same settings plus its namespace. Launchpad never edits another project's repo or labels its resources.

| Level | Behaviour |
|---|---|
| **Watch** (default) | Detects and explains. Never changes anything |
| **Ask me** | Suggests a fix and waits for approval |
| **Auto-heal** | Runs low-risk fixes itself. Risky fixes still need approval |

**Safety rules**
- Turning protection on creates the healer's permission in **that namespace only**. Turning it off removes it. No cluster-wide write access.
- The level is checked again just before acting, not only when the alert arrives.
- Missing or invalid settings mean Watch.
- Key everything by namespace **and** service. Limits apply per service, with an overall cap as well.
- If a dependency is broken too, act on the dependency. If the cause is unclear, ask.
- An approval never expires silently: log it and tell someone.
- A service can't raise its own level or limits from its own repo. Only the GitOps repo decides.
- The healer must keep working when Launchpad or the AI is down.

**Website features**
1. **Discover:** list running apps, including ones Launchpad didn't create.
2. **Readiness check:** health probes, metrics, limits, Rollout or not, and what is missing.
3. **Choose a level** with one click. A "Protected" badge appears only after the healer confirms it.
4. **Test protection:** breaks the service safely, shows detection, fix and verification live, and always cleans up. Never available for services that aren't test-safe.

Incidents come from the healer through a small read-only API. The website must not read its files directly.

---

## 10. How to work with me

- At the start of each session, read this file and `PROGRESS.md`. At the end, update `PROGRESS.md`: done, next, decisions, problems and how they were solved.
- Before each phase, explain in simple words what we're building and why, then start.
- After each phase, show me how to check it myself, and add to `docs/interview-notes.md`: the main ideas in plain words, 3 to 5 likely questions with answers, and the trade-offs.
- For small choices, pick the standard free option and note it. Ask only when it affects cost, security, data or the look of the product.
- When something breaks, explain the cause before fixing it. Fix the cause, and don't loosen a test to make it pass.
- Commit in small steps with clear messages. Keep code simple and readable.
- Tell me plainly when an idea of mine is weak.

### Resource limits
- Set requests and limits on everything. Keep at least 3 GB of RAM free on the laptop.
- At most three demo services and two previews at once. Short retention for logs and metrics.
- Don't run a local AI model alongside the full stack.
- The free AI tier is small, so keep live AI tests few and never enable billing.

### Cost traps
- GitHub: public repos and standard runners only. Larger runners are paid even for public repos. Keep the spending limit at zero.
- No paid tunnels, domains, hosted dashboards or SaaS trials.

---

## 11. What to measure

Record the method and raw output in `docs/evidence/`.

- Time from clicking Create to a healthy service: median and slowest of at least 10 runs
- Create success rate, including runs where the worker is killed
- Time from pull request to working preview
- Rollback time
- Blocked and allowed images in the security tests
- Healing score before and after, wrong actions, and recovery time
- RAM used by the whole platform

Never compare against a made-up "manual" time. If we want that comparison, I'll do the manual setup once and we'll time it.

---

## 12. Possible extensions (not now)

Tracing with OpenTelemetry and Tempo, AWS deployment, website and scheduled-job templates, cost per service, a Launchpad command-line tool, automatic dependency updates, and an "incident arena" where a person races the healer.

---

## Start here

1. Read this file fully, then read Self-Heal's `README.md`, `PROGRESS.md`, `docs/versions.md` and `remediation/`.
2. Summarise Launchpad back to me in 5 or 6 lines.
3. List anything unclear, risky or out of date, especially anything that could cost money.
4. Tell me exactly what I must set up by hand for Phase 0.
5. Then start Phase 0.
