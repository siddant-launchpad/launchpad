# Progress

## Start here in the next chat (written 2026-12-24, evening)

Phases 0 to 7 are proven. Phase 8 is built, live and checked. What is left needs you.

**On hold, needs you**
1. **The videos:** watch and upload Launchpad's (recorded, see below), and Self-Heal's. They come at the very end (decided 2026-12-24). Launchpad's script: `docs/video-script.md`. Self-Heal's script (`docs/demo-script.md` there) is up to date.

**Checked again before the video, 21:45 IST** (`docs/evidence/phase8/before-the-video.txt`): everything works, also with a fault in both projects at the same moment. Each healer repaired only its own app. Fixed: the API's docs page ran a script from a CDN (page removed), and error texts showed an internal step name. Live then: commit `ae5d937`.

**2026-12-25: the video script is now a run sheet** with setup, tabs, terminals and every command. Corrected: the button says "Create bookings", and `invoices` fails in the healing scene only while someone uses it, so a loop does that. `make policies` borrows the image of `invoices`, no longer of `emails`, because `emails` gave up its place (17 of 17). So `infra/heal-tests.py` can't run as it is: it needs `emails`.

**Later that day:** the GitHub login works: you signed in, deleted `emails` and created `booking` (healthy after 208 s). For the video, `booking` has to make room, and the new service is called `reviews`. The run sheet now has Grafana in the healing scene, and pauses OBS instead of cutting. Fixed the same day: the form refuses a deleted service's name. Live: commit `977b91e`, signature checked first.

**2026-12-25, 14:10 IST: Launchpad's video is recorded,** without a voice, with English captions: 2 min 54 s, `~/Videos/Launchpad/launchpad-demo.webm` and `.srt` (not in Git). Recorded by a script in a headless browser with the API token, so the pages show "admin". Metrics comes from Launchpad's own page, not Grafana. `booking` was deleted. `reviews` was the first take, healthy after 157 s, and deleted too. The service in the video is `ratings`: healthy after 237 s, and still running. Healing took 205 s and 223 s. Pull request 4 of `orders` is closed. The names `reviews` and `ratings` are used now. Not uploaded.

**Decided 2026-12-24** (left to me)
- **Two healers stay, at least until the videos are done.** Moving Launchpad's services to Self-Heal's main healer would turn on the AI adviser for them, and the healing scores were measured without it. So keep Self-Heal's branch `launchpad-healing`: `launchpad-gitops/apps/healer.yaml` runs from it.
- **`emails` stays without the preview comment,** as you decided before. Its previews work.

**Good to know**
- The API can be used without the browser: `curl -H @$HOME/.config/launchpad/api-header http://launchpad.localhost/api/...`. Never print that file.
- `make e2e` on this laptop: `BROWSER_PATH=$(command -v brave-browser) make e2e`. Playwright's own browser is not installed here.
- `make web` and `make e2e` both write `web/dist`, so don't run them at the same time. The other parts of `make test` can run side by side.
- The healer allows 6 repairs an hour, 3 for one service, with 10 minutes in between.
- Clean up at the end: the local branches `phase-7` and `phase-8` (both are in `main`), and the test database `launchpad-test-db` in Docker.

## Phase 8: launch (built and live, video open)
- **Public demo:** https://siddant-launchpad.github.io/launchpad/. It is the real website with recorded data and a banner that says so. Recorded again on 2026-12-24 at 13:54 UTC. It contacts only its own address (browser test). Its Previews page shows a real one: pull request 3 of `orders`, closed since.
- **Live was commit `c1177ca`** (newer since: see `before-the-video.txt`), signature checked first, 50 of 50 requests answered during the change. Commits after it change only the recording and documents.
- Browser tests of the main journey and of the demo, also in CI. `docs/threat-model.md`, checked against the running system. Final video script. README brought up to date.
- **All phases checked again on 2026-12-24, 20:25 IST** (`docs/evidence/phase8/full-check.txt`). Found and fixed: a merged change of `invoices` was never released, because an upload to the registry broke off. The shared build now tries three times. The website showed nothing of it, so the service page now says when the newest build on `main` failed, with a link to GitHub (`docs/evidence/phase8/failed-build.txt`).
- **Last check** (`docs/evidence/phase8/last-check.txt`): `make up` twice without a change, 24 of 24 apps healthy, all tests, 4 of 4 browser tests, policies 17 of 17.
- From a clean clone `make test` passes (`docs/evidence/phase8/clean-clone.txt`). `make up` from it works too, on the cluster that was already running. **An empty cluster and a second computer are not tested.**
- Accessibility: 100 on every page checked, after a fix on Previews. The whole platform, with Self-Heal, uses 5.8 GiB.
- **No secrets in Git:** gitleaks over the whole history of all three repos. 88 findings, each proven to be an encrypted value or an image tag (`docs/evidence/phase8/secret-scan.txt`).
- Found by the browser test: nobody could press Create in the demo, because all places were taken in the recording.

## Phase 7: previews (done and proven, 2026-12-24)
- Each pull request gets its own copy with its own address, test data and a comment. Proof: `docs/evidence/phase7/`. Decision: ADR 10.
- 215, 200 and 181 s until ready. Closing removes everything. Two at once, the third waits. The end after 24 hours was tested by moving the start time in the database.
- A pull request's image is refused in the real service's namespace. `make policies`: 24 of 24.
- **Run again the same day** (`preview-second-run.txt`): link after 193 s, ready after 220 s, everything gone 75 s after closing, policies 24 of 24.
- `orders` and `emails` are older than previews, so they lacked the comment step, and `orders` the test data. Fixed for `orders` by merging its pull request 1: healthy 377 s after the merge, 177 of 177 requests answered. **Tried with a new pull request, number 3, closed since** (`preview-third-run.txt`): one comment, 100 test visits, ready after 245 s, everything gone 81 s after closing. `emails` still lacks the comment step (left as it is, your decision).
- `make policies` asks only 17 questions when no preview of `orders` runs.
- Fixed: a preview said "failed" while its image was still being signed.

## Phase 6: healing (measured 2026-12-24, merged into Self-Heal the same day)
- Off, watch, ask and auto on each service, "Test protection", Incidents, and Other apps. Contract: `docs/healing-contract.md`. Decision: ADR 9.
- Live tests of watch, ask with an approval, a second answer that is refused, and an enrolled demo app: `docs/evidence/phase6/levels-live.txt`. Switched off, the healer's role in that service is gone.
- Score: 3 of 10 before the improvements, 27 of 30 after them, 1 of 2 unseen (`docs/results.md`). A healthy service was restarted in 5 of 10 runs before, in none of 36 after.
- **All four misses had one cause:** scenario 9 makes a repair fail, and the healer then doesn't try that fix again for an hour. The test script didn't wait for that. Corrected and repeated: 4 of 4, listed apart.
- **Known limit:** in that hour a different fault in the same service isn't repaired either. Left as it is, so the measurement stays valid.
- Self-Heal's own latency and error tests pass, as before (`self-heal-after.txt`). That is its old engine with the new healer beside it. The branch: 130 of 130 unit tests.
- **After the merge** both pass on the new engine too (`self-heal-merged.txt`): latency recovered after 117 s, errors after 113 s. In the error test the healthy `frontend` was restarted as well. That is not new: Self-Heal's own demo kept its older rules, and only services that opted in got the search for the cause next door. **Fixed on a branch the same day,** Self-Heal's pull request 2. Both live tests on it: only the api was restarted, also when the AI said "none". **Merged and deployed on 2026-12-24** (engine image `f411cb8`, the same code as tested; the live tests were not run again after the merge).
- Fixed: incidents stayed on "Needs a human" after their alert had ended.

## Phase 5: observability and rollback (finished 2026-12-24)

### Done
- **The shared chart** gives every service eight alerts, one goal (99.5% of requests, or 99% of jobs, succeed) and a Grafana dashboard. Self-Heal needed no change.
- `docs/healing-contract.md`: the fixed names and labels of the alerts, and what Phase 6 will build on.
- **On the website:** Metrics and Logs tabs, firing alerts, Roll back, "Which services does it need?", and the Service map. `make grafana` opens Grafana.
- **Roll back** shows what will change, commits the earlier digest and follows it until healthy. Tested with the worker killed before and after every outside call.

### Proof (`docs/evidence/phase5/`)
- **A brand-new service has working alerts without any setup** (`brand-new-service.txt`): `invoices` was created with one request and healthy after 151 s. It had its alerts, its goal and its dashboard at once. 107 s after I began to crash `orders`, which it needs, its own alert `ServiceHighErrorRate` fired.
- **A bad release is stopped by the canary check** (`canary-stops-bad-release.txt`): a version that failed every request got half of the traffic and was stopped after 58 s. The old digest was put back in Git.
- **Rollback through Git** (`rollback.txt`): a fault that nobody touched during the canary went live. The alert fired 95 s after people started to use the broken page. Roll back took 95 s, about 3 s of it in the cluster. The version I left was not released again. Six more on `invoices`, back and forth: all succeeded, 3507 of 3507 requests answered. To the older version 115 to 148 s, to the newer one 183 to 264 s, because that one gets the canary again.
- **Alerts** (`alerts.txt`): fired by a real fault. Slow answers after 95 s, stuck queue after 212 s, out of memory after 45 s, crash loop after 95 s, no pod ready after 198 s, failing requests after 95 s, Valkey not ready after 80 s, and the error budget. So all eight.

- **The map and the dependencies** were tested with that real dependency. Nothing restarted. The Roll back button was clicked in a real browser on a copy of the live data, and saved the right run.
- **Accessibility** (`lighthouse.txt`): 100 on all five new pages, desktop and phone.
- 99 backend and 26 website tests.

### Needs you
Nothing blocks. When you are awake: sign in at http://launchpad.localhost and look at `invoices`: Deployments, Metrics, and the Service map. I can't sign in as you, so I tested the pages on a copy of the live data.

### Next
Phase 6: self-healing for any service.

### Decisions
- **A rollback to an older version skips the canary** (ADR 8). It goes to a version that was already healthy, while users see errors.
- **The worker asks for the alerts, the API asks for charts and logs.** The API builds every query itself. The browser sends only a time range and a search text.
- **Our own small charts, no chart library.** Each chart is one line. React Flow (MIT, free) draws the map.
- **No answer from Prometheus means "unknown", never "healthy".**

- **You allowed the night's work in advance (2026-12-24):** everything in the phase plan without asking, and only hold what strictly needs you. `tickets`, a test service without data, was deleted to make room for `invoices`. Its repo is archived.

### Problems and how they were solved
- **A log line whose text isn't text would have broken the Logs page.** Found by reading the code again. Now everything is shown as text.
- **The goal stayed empty on every quiet service.** It is an average of short windows, and a window without traffic was 0/0 = NaN, which spoils the whole average. Found on the page, not by a test. Now such a window records nothing.
- **A crashed service was killed again by its own health check,** 1 s after it had started. Kubernetes still counted the failed checks from before the crash. After six crashes `orders` needed 8 min 29 s to come back, and 2 min 49 s with a startup check (`startup-check.txt`, one run each).
- **The budget alert showed twice,** once as critical and once as warning. Now once.
- **The dashboard said "No data" when nothing failed.** Now 0%.

### Known limits
- Alerts show on the website only. Nobody gets a message until Phase 6.
- With little traffic, a single failure can set off the budget alert. That one never changes the health word.
- The goal covers the two days that Prometheus keeps here.
- **The goal doesn't see an outage.** The service counts its own requests, and one that is down counts nothing. `orders` was down for minutes and still had 100% of its allowed failures left. `ServiceDown` and `ServiceCrashLooping` cover that. Counting at Traefik would be the real fix.
- A job that runs longer than about 4 minutes sets off "queue stuck".
- "No pod is ready" can fire during a very slow first launch.
- Everybody who is signed in can read the logs of all services. The database's own logs are not shown.
- A service from before Launchpad has no earlier version to roll back to until its second release.
- The map shows what developers declare, not measured traffic.

## Checkpoint: portfolio ready (2026-12-24)

### Done
- `README.md`: what it is, diagram, screenshots, results with their raw output, how to run it, what is not built yet, honest limits.
- `docs/video-script.md`: about 2 minutes. Create a service, then try to sneak in an unsigned image. The command was run for real: refused after 5 s, `orders` kept answering.
- **Screenshots show real data.** They come from this website on a copy of the live database (without the sign-in sessions), taken in Brave.
- Checked: `make up`, `make test` in its five parts, the README's links and its public signature check with Docker.

- **A brand-new service with the cluster's rules on:** `tickets`, healthy after 3 min 9 s without help, all 6 security checks pass (`docs/evidence/phase4/new-service.txt`). `security` was deleted for it: nothing left over, repo archived. One run.

- **A background worker with the rules on:** a new version of `emails` was admitted and healthy 332 s after the push (`docs/evidence/phase4/worker-release.txt`). All three services now pass all 6 checks.
- **Written late:** `docs/architecture.md` and seven decision records in `docs/adr/`, with the honest comparison with Backstage. The brief asked for them from the start.

### Not done
- **Nobody has looked at the live Security page while signed in.** Its data is checked, and the page was seen on a copy of the live data.
- **The video itself.** Only you can record it.
- Running it from a clean clone, on another computer (Phase 8).

### Next
Phase 5: dashboards, alerts, logs and rollback.

## Phase 4: supply-chain security (finished 2026-12-24)

### Done
- **SBOM:** every build writes a list of all packages in the image (Syft), signed and attached to the image's digest. Adds 11 s to a build.
- **Kyverno 1.20.0** with two rules, only for namespaces with the label `launchpad/service: "true"`. `signed-by-launchpad`: signed by our workflow, named by digest. `safe-pods`: only the service's own image, no root, no extra rights, CPU and memory limits. First in audit mode (8 of 8 running objects passed), then enforced.
- **Security page** and a Security tab per service: signed, scanned, SBOM, limits, health checks, rights. Every gap says how to close it. The worker checks each new version once, against the registry and the cluster.
- A refused release shows the cluster's own reason in the launch steps.

### Proof of "Done when" (`docs/evidence/phase4/`)
- **A normal service deploys** (`normal-release.txt`): a commit to `orders` was built, admitted and healthy with both rules enforced. 1435 of 1435 requests were answered meanwhile, and all 6 checks pass. This was a new version of an existing service, not a brand-new one. That was tested later the same day with `tickets` (`new-service.txt`).
- **Blocked with a clear message** (`policies.txt`, `make policies`): an unsigned image, an image signed by someone else, a privileged pod, and 12 more. 16 of 16 as expected.
- **Around Launchpad** (`bad-release.txt`): an unsigned image put into the GitOps repo by hand was refused after 8 s. The old version kept answering, 253 of 253.
- **System namespaces are not locked out** (`outside.txt`): 5 other namespaces accept pods, also with Kyverno's pod deleted. Service namespaces then refuse everything.
- 74 backend and 17 website tests. All 22 apps healthy, 4.8 GB RAM available.

### Decisions
- **The new policy kinds** (`ImageValidatingPolicy`, `ValidatingPolicy`): Kyverno no longer runs the old `ClusterPolicy`.
- **The rules also check the Rollout.** So a bad release stops at Argo CD, before the old version is touched.
- **Fail closed:** if Kyverno is down, no new service pod starts. One Kyverno pod only, to save RAM.
- **"Scanned" follows from "signed",** because the pipeline scans first and only then signs.

### Problems and how they were solved
- **A refused release blocked the next good one for 24 minutes.** Argo CD kept retrying the refused commit, up to 10 times, and didn't look at newer ones. Found because the normal release came after a refusal test. `retry.refresh: true` makes each retry use the newest commit: 27 s now (`recovery-after-refusal.txt`). My first refusal test missed this, because it went back to the version that was still running.
- **The next release showed the refusal of the one before.** The worker now checks that Argo CD's message is about the current commit.
- **4 of 16 bad pods were refused by the wrong rule at first,** so the signature rule wasn't really tested. Two test images in `orders`' registry (`policy-test-unsigned`, `policy-test-signed-elsewhere`) fix that. `make policies` needs them: don't delete them.
- **The service page was too wide on a phone** with its fourth tab.

### Known limits
- Kyverno can't yet check which repo called our workflow. That needs 1.20.1, which was only a release candidate on 2026-12-24. Launchpad checks it before its own deploys, and each namespace may only run its own image.
- Whoever can write to the GitOps repo or the shared workflow can change the rules.
- `kubectl debug` containers are not covered. Only a cluster admin can add them.

## Phase 3: website (finished 2026-12-23)

### Done
- Inspiration: cercli.com, for the hover menus and the yellow accent. Backgrounds chosen by you: `#212A31` (dark) and `#D3D9D4` (light).
- `docs/design.md`: the design guide. `docs/design/mockup.html`: a clickable mockup with sample data. It replays the recorded launch of `worker-test`.

- **Backend for the website:** GitHub login, roles, live health, build parts and logs, live updates, activity. Migration `0002`, also tried on a database that already held data.
- **Website (`web/`):** front page, Create, live launch, My services, Service page (Overview, Deployments, Settings with delete) and Activity. Hover menus, `Ctrl+K`, dark and light, phone and desktop.

### Checked on the laptop, with a pretend GitHub (not yet the real thing)
- Create from the form, watch the steps, refresh midway, finish. A launch with failing tests shows why, and what was cleaned up.
- axe-core in a real browser: no faults on 9 pages, in both themes, at phone and desktop width.
- 68 backend and 14 website tests. The real image on a read-only disk: 126 of 256 MiB.
- GitHub answers 404 for the log of a job that still runs, so a log appears when its job has ended.

### Proof of "Done when" (`docs/evidence/phase3/unaided-launch-from-the-form.json`)
You signed in with GitHub and created `security` from the form. It was healthy after 2 min 32 s without help. The server's log shows 105 loads of the launch page while it ran, each picking the run up again. http://security.localhost answers, and the cluster runs the digest that was signed.

### Next
Phase 4: supply-chain security (SBOM, Kyverno, scorecard page). `orders`, `emails` and `security` fill the limit of 3 services, so its tests need one of them deleted, or images that never start.

### Ten timed launches (2026-12-23, `docs/evidence/phase3/ten-launches.jsonl`)
- **10 of 10 healthy without help. Median 2 min 53 s, fastest 2 min 39 s, slowest 3 min 17 s.** `python-api` without a database, one after the other, started with the form's request by `infra/time-launches.py`. Median per step: build 97 s, healthy 48 s, everything else 24 s.
- Two earlier launches with a half-right fix took 3 min 2 s and 11 min 14 s (`two-launches-first-fix.jsonl`). They are not in the numbers above.
- `payments` and the 12 test services are deleted, their repos archived.

### Accessibility
- Lighthouse 13.9.1: 100 on 9 pages at desktop and phone size, the signed-out front page included, also on the live site (`lighthouse.txt`). One theme only; axe-core covered both before.

### First real launch from the form (2026-12-23, raw output in `docs/evidence/phase3/`)
- Signed in with GitHub, created `payments` in the form, refreshed about 17 times during the build and again later: the page always picked the run up. It answers at http://payments.localhost.
- **It took 12 min 26 s, and needed help.** Everything up to the deploy took 2 min 8 s. Then the image download stalled at 13.6 of 14.9 MB of one layer. The missing bytes were fetched by hand and their checksum compared. Without that, it could have been undone after 15 minutes.

### Deployed (2026-12-23)
- Now: image `sha256:4cd72533…`, commit `f34d76b`, signature checked first. No failed request during the change. Earlier:
- Image `sha256:c9154201…`, signed by `ci.yml` for commit `8863646`, checked before the deploy. Migration `0002` ran on the live database. All 19 apps healthy, `orders` kept its visit counter, 5.0 GB RAM available.

### Decisions
- **The API serves the website,** instead of a separate web server as drawn in the brief: one image, one signature, one address, so no cross-site rules. The nginx test page goes away.
- **Roles live in the GitOps repo** as GitHub user numbers. Who may do what is a reviewed commit, and a number survives a rename. Everybody else who signs in is a viewer.
- **The GitHub token of a sign-in is used once and never stored.** The browser holds a random key in an HttpOnly cookie, the database only its hash.
- The API token stays for scripts and acts as admin.

### Problems and how they were solved
- **Steps that worked at the first try showed 0.0 s.** Postgres' `now()` is when the transaction began, before the attempt. The end now uses `clock_timestamp()`, so the last attempt counts.
- **Live updates could stop for good** when the API restarts: the browser gives up after a 502 or 503. The page now opens a new connection itself.
- **A new API pod counted as ready before the migration.** Its check read an old column only. Now it reads all of them.
- **The deploy hung for 32 minutes.** One image layer stopped halfway on a dead connection, and the kubelet waited for it. The missing part was downloaded in pieces, its checksum compared, and added to the cluster's image store; then the waiting pods were recreated. In that time the website's address gave a 404, because the old page was removed in the same commit. The API and all services kept running. The same happened to `payments` later that day: one connection to GitHub's image host gave about 50 KB/s. containerd uses one connection per layer and counts a trickle as progress. Next time: remove the old thing only after the new one runs.
- **Fixed: launches no longer depend on that download.** Every service downloaded the same 15 MB of packages under a new fingerprint. First try: fixed file times, so equal content gives an equal layer. Two CI builds agreed, but `bench-2` still got another layer: Docker lists the same files in one of two orders, depending on the machine. Now `python-base` holds the packages, built once by `base.yml` and named by digest. A launch downloads 14 KB, and CI checks that a service adds less than 1 MB.
- **Deploys on a slow connection:** `make prefetch IMAGE=...` loads the image in small pieces first (118 MB in 3 min 54 s, against a 32-minute stall). A release usually adds 0.3 MB now.
- **`opentelemetry-api` was not pinned** in the templates; it came along with fastapi. Pinned.
- **On a phone** there was no way to sign out, and the service page was too wide.

## Phase 2: create-service engine (finished 2026-12-23)

### Done
- `backend/`: API and worker, two processes from one signed image, with their own Postgres in namespace `launchpad`. The API is at http://launchpad.localhost/api (token in `~/.config/launchpad/api-header`).
- **Create:** check, repo, code, build, image, gitops, healthy. **Release:** every new successful build on `main` is deployed by itself. **Delete:** typed name, and an explanation of what is lost.
- One ApplicationSet runs every folder in `services/`. `orders` and `emails` moved over without a restart (same pods and volumes).
- The GitHub App has the Administration permission, and `orders` and `emails` are on its list.

### Proof (raw output in `docs/evidence/phase2/`, one run each)
"Killed" means the worker got a SIGKILL once in every step.
- **Create, killed in all 7 steps:** live after 205 s. One repo, one starter commit, one GitOps commit.
- **Create of a worker service, not killed, final version of the code:** healthy after 163 s. Deleted again afterwards, without kills.
- **Early undo, killed:** its build was cancelled on GitHub. Everything gone after 52 s, the repo deleted because it held only starter code.
- **Late undo, killed in all 10 steps:** folder, namespace and volumes gone, repo archived, after 272 s. The time limit of "healthy" was reached by moving its clock forward in the database.
- **Delete, killed in all 3 steps:** 63 s. Nothing left in the cluster, repo archived.
- **8 identical requests at the same moment, then killed in all 7 steps, on the final code:** one run, one repo, one starter commit, one GitOps commit, live after 192 s (`identical-and-killed.txt`). Added in a second check: the first test of 8 requests also gave one run, but that create failed (`undo-early`), and the first killed create ran before the last code fix.
- **Good release:** 336 s from push to fully live, 120 s of it the canary pause. 0 of 611 requests failed.
- **Release that crashes only in the cluster:** stopped, and Launchpad put the old digest back in Git by itself, 380 s after the push. 0 of 691 requests failed. Launchpad's own worker was upgraded in the middle of it.
- **Other requests:** a clash, a fourth service, a bad name and a delete during a create are refused with a reason.
- **Tests (44):** the worker is killed before and after every outside call of a create, two kinds of undo, a stopped release and a delete. Two safety checks were removed on purpose, and the tests noticed.
- **A real power loss:** the laptop's battery ran out. All apps came back healthy and no data was lost (visit counters and three full database dumps checked).
- **Memory:** API 85 MiB, Postgres 47 MiB.

### Failed on the way
- **Two live creates ended with a repo left behind** (`undo-early`, `undo-build`; output in `create-killed-no-access.txt` and `undo-build.txt`). See "Problems". Launchpad reported both as left over.

### Left over, to remove by hand
- `final-check` is archived. The other test repos of this phase are gone from GitHub (checked 2026-12-23).

### Not measured
- The 10 timed creates from Section 11 of `CLAUDE.md`. Better measured from the website's button, in Phase 3.

### Next
Phase 3: the website, starting with your inspiration screenshots and `docs/design.md`.

### Decisions
- **The lock on a run is a database lock, not a timer.** When the worker dies, Postgres frees the run at once.
- **The run id marks everything a run makes** (repo description, commit messages, `values.yaml`). That is how a restarted worker recognises its own work, and how undo knows what it may remove.
- **An undo deletes a repo only if it holds nothing but the starter code and no image was published.** Otherwise it archives it. A normal delete always archives.
- **The signature must match the exact commit,** not only the workflow and the repo.
- **Applications are called `svc-<name>`,** so a service named `loki` can't take over Self-Heal's `loki`.
- **The namespace belongs to the service's chart,** so deleting a service in Git also removes its data. The confirmation says so.
- **Time while the laptop is off doesn't count** towards a step's limit, or `make stop` would undo a half-finished create.
- **One API token for now,** everyone is admin. Phase 3 replaces it with GitHub login and roles.
- The App's key is in `launchpad-gitops` as a Sealed Secret: only this cluster can open it.

### Problems and how they were solved
- **New repos the App could not open.** With a token that has fewer rights than the App, GitHub made the repo but didn't put it on the App's list. It worked before only because the App had no extra right to leave out. Now the "create repo" call uses a full token, and the step waits until the App can reach the repo. GitHub's docs don't mention this.
- An empty answer from the cluster was read as "doesn't exist". A test found it.
- Trouble with one service's repo would have held up the releases of all services after it. Each is now checked on its own.

## Phase 1: golden templates (finished 2026-12-23)

### Done
- `templates/`: Python API and worker. `templates/render.sh` turns one into a service.
- `charts/service`: one chart for both kinds. `.github/workflows/service.yml`: the shared build.
- Two real services made by hand from the templates: [`orders`](https://github.com/siddant-launchpad/orders) (API with Postgres, http://orders.localhost) and [`emails`](https://github.com/siddant-launchpad/emails) (worker with Valkey). Both keep running as demo services.

### Proof (raw output in `docs/evidence/phase1/`, one run each)
- **Build:** both images tested, scanned (0 critical vulnerabilities with a fix) and signed. They were public at once. The signature check refuses a wrong workflow and a wrong calling repo.
- **Deploy:** 38 s from the GitOps commit to both healthy, with Argo CD refreshed by hand.
- **Good release under traffic:** 1638 requests, 0 failed. Fully live after 152 s, 120 s of which is the canary pause. The `preStop` wait does its job.
- **Release that returns errors:** stopped by the canary 78 s after the push. 150 of 970 requests failed, over about a minute. Then 60 of 60 were fine.
- **Release that crashes on start:** given up after 188 s. The old version kept working.
- **Fault switches:** refused without the token, end by themselves, leave no trace in the logs. A memory leak was killed after 29 s.
- **Network fence:** other services' databases, Self-Heal, Prometheus, Argo CD, the Kubernetes API and the home network are blocked. The same targets answer a pod without a fence.
- All 13 Self-Heal apps are still Synced and Healthy.

### Not tested
- The scan has never had a vulnerable image to refuse, and no pull request build has run yet.
- The router itself: it answers nobody on the ports tried, so "blocked" proves nothing there.

### Self-Heal
The change Phase 2 needed is live since 2026-12-23 (commit `21c9dc3`): Argo CD's ApplicationSet controller now runs. It uses 30 MiB just after starting (limit 128 MiB), no other Argo CD pod restarted, and all 19 apps stayed Synced and Healthy.

### Decisions
- **One namespace per service, `svc-<name>`,** with a network fence: no access to the rest of the cluster, the Kubernetes API or the home network.
- **Shared files are stored once** (`templates/shared`) and copied into every service.
- **Faults need a token, end by themselves (10 minutes at most) and are not logged,** so the healing AI can't read the answer.
- **Jobs run at least once.** Unfinished jobs go back in the queue when a worker starts, so `handle()` must be safe to repeat.
- **Each service's Application pins the chart to a commit,** so a chart change never releases every service at once.
- **After a stopped release, Argo CD shows Degraded until Git is changed back.** Phase 2 must commit the old digest again.
- **The canary only sees real traffic.** A broken version that gets no requests passes. A version that never becomes ready is rolled back after 3 minutes.

### Problems and how they were solved
- **The scanner trusted the service's own files.** Trivy and its action read `.trivyignore` and other files from the folder they run in, so a service repo could have hidden findings or run code in the signing job. The code is now checked out into a subfolder.
- **A test script committed an empty digest.** The chart refused it and the service kept running. Phase 2 must check the digest before it commits.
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
- **RAM is the main risk.** About 1.8 GB is left above the 3 GB floor for Postgres, the API, the worker, Kyverno and three demo services.
