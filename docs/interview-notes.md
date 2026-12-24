# Interview notes

The big decisions, each with its price, are in [adr/](adr/). Read those first.

**The question you will get: why not Backstage?** Backstage is better at finding things: a catalog of all software and its owners, documentation next to the code, and many plugins. My problem was another one: launching a service safely, and surviving a crash halfway. I would have written that part anyway, and Backstage asks for at least 6 GB of memory on a 16 GB laptop. In a company with many teams I would take Backstage and call my engine from one of its templates. Don't say "Backstage can't resume a failed run": since 1.55 it can, if you turn that on.

## Phase 0: Foundation

**In plain words:** I added a front door (Traefik) and a delivery path (Argo CD watching a Git repo) to a cluster I already had. From now on, changing the cluster means making a commit.

**Main ideas**
- **GitOps:** Git holds the wanted state. Argo CD compares it with the cluster about once a minute and corrects any difference. A page change was live 62 s after the push.
- **App of apps:** I apply one Application by hand. It points to a folder, and every file in that folder is another Application.
- **Gateway API:** the successor to Ingress. The platform owns the `Gateway` (the door), and each service owns its `HTTPRoute` (the sign on the door).
- **Project fence:** an Argo CD `AppProject` lists the repos, namespaces and cluster-wide kinds Launchpad may use, so a mistake can't land in Self-Heal's namespaces.

**Likely questions**
- Q: Why two repos?
  A: They have different jobs and different writers. `launchpad` holds code and the workflow that signs images. `launchpad-gitops` holds what runs. Launchpad's GitHub App can write only to the second one, so a stolen App key can't change how images are signed.
- Q: Why share a cluster with Self-Heal instead of making a new one?
  A: RAM. The existing one already uses over 4 GB of my 16 GB, and monitoring twice would double that. The price is that the two projects can affect each other, which is why I fenced Launchpad in.
- Q: Tell me about a problem you found.
  A: kind opens port 80 on every network interface, so anyone on the same Wi-Fi could have opened my platform. I added a NetworkPolicy that accepts only the kind network. My Wi-Fi uses 172.16.x.x, so the common shortcut of allowing the whole 172.16.0.0/12 "Docker range" would have let everyone in.
- Q: Why does Traefik stop before the new one starts?
  A: It uses fixed ports on a single node. Two copies can't hold port 80 at once, so the usual "start new, then stop old" would hang forever. The cost is a short gap during upgrades.
- Q: Why polling and not webhooks?
  A: GitHub can't reach my laptop, and I didn't want a tunnel. Polling costs up to a minute of delay.

**Trade-offs and limits**
- One node, one Traefik: nothing here is highly available.
- HTTP only. Browsers treat `*.localhost` as secure, so login will still work, but a real deployment needs HTTPS.
- Terraform state is on my laptop. Fine for one person, wrong for a team.

## Phase 1: Golden templates

**In plain words:** I made two starter kits, an API and a background worker. Copy one, push it, and GitHub tests, builds, scans and signs it. The cluster then runs it with health checks, metrics, a network fence and careful releases, and the developer writes none of that.

**Main ideas**
- **Golden path:** the easy way is also the safe way. The developer edits `main.py`; everything else is provided.
- **One shared workflow:** service repos only *call* it. The signature names that workflow, so the cluster can later ask "did this image go through our steps?"
- **Digest, not tag:** a tag can be moved to another image. A digest is the fingerprint of the exact image that was tested.
- **Canary release:** the new version starts next to the old one. Prometheus is asked for errors and slowness every 30 s, and two failed checks bring the old version back.
- **Liveness and readiness:** `/healthz` asks "should I be restarted?", `/readyz` asks "should I get traffic?". The database is checked only in `/readyz`, because restarting an API doesn't repair its database.
- **At-least-once jobs:** a job moves to a `processing` list while it runs. If the worker dies, the job is still there and runs again, so work must be safe to repeat.

**Likely questions**
- Q: Why does the test job have fewer rights than the image job?
  A: Tests run the service's own code, which we don't control. That job can only read. Only the image job can push and sign, and it never runs the service's tests.
- Q: How could a service cheat your scanner?
  A: Trivy reads ignore files from the folder it runs in, so a repo could have hidden its own findings. The code is checked out into a subfolder, so those files are never picked up.
- Q: Anyone can call your public workflow. Is the signature worth anything?
  A: Not by itself. The certificate also names the calling repository, so both are checked. I tested the right pair and both wrong ones: the wrong ones are refused.
- Q: How do you know the network fence works, and that the target wasn't just down?
  A: I ran the same probes from a pod without a fence. That caught two bad tests of mine: a wrong port, and a router that never answers anyone.
- Q: Does the canary work? Show me numbers.
  A: I shipped a version that failed half its requests, with 10 requests a second running. It was stopped 78 s after the push. 150 of 970 requests failed before that. A good release under the same traffic lost none of 1638. One run each.
- Q: What does the canary miss?
  A: A broken version that gets no traffic. No requests means nothing to measure, and that has to count as healthy, or quiet services could never release.

**Trade-offs and limits**
- With one replica, "50%" means one old and one new pod, so a bad release reaches about half the users until it is stopped.
- Each Postgres and Valkey is a single pod without backups. Fine for a laptop, not for production.
- The scan fails only on *critical* vulnerabilities that have a fix. Others pass.

## Phase 2: Create-service engine

**In plain words:** one API request now makes a whole service: repo, code, build, signature check, GitOps commit, healthy. The work is a checklist saved in Postgres. If the worker dies, the next one reads the checklist and carries on.

**Main ideas**
- **State machine in the database:** a run has steps, and each step is waiting, running, done or failed. The worker does one attempt at one step, saves the result, then looks for work again. Waiting for a build is not a blocked thread, only "ask again in 10 seconds".
- **The job queue is the same table:** `FOR UPDATE SKIP LOCKED` means "give me a run nobody else holds". The lock belongs to the database connection, so when the worker dies, Postgres frees the run at once. No timeouts to tune, no extra broker.
- **Idempotent steps:** the dangerous moment is after GitHub did the work but before we saved that. So every step first looks for its own earlier work. The run id is written into the repo's description, the commit messages and `values.yaml`, and that is how a step recognises it.
- **Three kinds of "no":** *not yet* (ask again), *trouble* (try again, more and more slowly) and *never* (stop and undo).
- **Undo:** cleanup steps run through the same engine, so they survive a kill too. They remove only what carries this run's id, and they list what they could not remove.
- **ApplicationSet:** one object that makes an Argo CD Application for every folder in `services/`. Launchpad only adds or removes a folder.

**Likely questions**
- Q: What happens if the worker dies right after creating the repo?
  A: The next worker tries to create it again and GitHub answers "name already exists". It then reads the description: our run id means it is ours, so carry on. Any other description means it belongs to someone else, so stop and don't touch it.
- Q: How do you know it survives a kill at every step?
  A: The tests run the real engine and a real Postgres against a pretend GitHub, and kill the worker before and after every single outside call. I also broke two safety checks on purpose to see the tests fail. Then I killed the real worker in every step of a real create.
- Q: Two people send the same request at the same moment. What happens?
  A: One service. The database has a unique index on the name of every service that isn't gone, and create requests take turns. The second one gets the first one's run back.
- Q: Why not Temporal or Celery?
  A: Another server to run in 16 GB of RAM, for a handful of runs a day. The price is that I had to build retries, timeouts and kill tests myself. With many workflows or many teams, I would choose Temporal.
- Q: What can an attacker do with the GitHub App's key?
  A: Write to `launchpad-gitops` and the service repos, and since undo needs it, also archive or delete them. Launchpad uses that right only in short-lived tokens, but a stolen key has all of it. They can't change the signing workflow, because the App has no access to `launchpad`.

- Q: Tell me about a bug your tests could not find.
  A: The App must be able to delete repos, so I gave it that right and let everyday work use a token without it. All tests passed. On the real GitHub, new repos then appeared that the App itself could not open: with a trimmed token, GitHub made the repo but never put it on the App's list. A live run without kills ruled out my first suspect. Now only the "create repo" call uses a full token, the step waits until the App can reach the repo, and the pretend GitHub in the tests behaves the same way.

**Trade-offs and limits**
- The run is locked while a step talks to GitHub, so one slow answer holds up one database connection. Fine for one worker, not for hundreds.
- GitHub is asked again and again instead of telling us. Unchanged answers cost nothing from the rate limit (ETag), but a release starts up to 30 seconds late.
- A build that fails because of a hiccup at GitHub undoes the whole create. The App may only read Actions, so it can't restart a build.
- Deleting a service deletes its database. There is no backup, and the confirmation says so.

## Phase 3: Website

**In plain words:** a developer signs in with GitHub, fills in one form and watches the launch happen: repo, code, tests, build, scan, signature, deploy, healthy. Every light on that page is a real step. Close the tab, refresh, or restart the API, and the page picks the launch up again, because the truth is in the database and not in the browser.

**Main ideas**
- **The page shows the state machine, it doesn't have its own:** Phase 2 saves every step in Postgres. The website only reads that. So "refresh midway" needed no special code.
- **Server-Sent Events:** the browser opens one normal HTTP request and the server keeps sending lines on it. One direction is enough here, and the browser reconnects by itself. After a 502 or 503 it gives up, so the page opens a new one.
- **Sign in with GitHub (OAuth):** GitHub sends the browser back with a short code. Our server swaps the code for a token, asks "who is this?" once, and throws the token away. `state` proves the answer belongs to our question; PKCE makes a stolen code useless.
- **Session cookie:** the browser holds a random key in an HttpOnly cookie, so scripts can't read it. The database has only its hash, so a stolen database gives no working sessions.
- **CSRF:** a browser sends cookies by itself, also when another site triggers the request. So every change must also carry our own `Origin`, and the cookie is `SameSite=Lax`.
- **Roles are checked in the backend,** on every request. Hiding a button is only politeness. Who is admin is written in the GitOps repo, so giving someone rights is a reviewed commit.
- **A golden base image:** all services share one base image with Python and the common packages, built once, signed, and named by digest. The cluster keeps that layer, so a launch downloads only the service's own code: about 55 KB instead of 15 MB.

**Likely questions**
- Q: Why Server-Sent Events and not WebSockets?
  A: The server talks and the browser listens. SSE is plain HTTP and reconnects by itself. I would choose WebSockets for something two-way, like a terminal.
- Q: How do you know the progress bar is honest?
  A: There is no timer in it. Each step comes from the database, and test, build, scan and sign come from GitHub's own job list with its own start and end times. A log appears only when GitHub gives it out, which is after the job ends.
- Q: What can someone do with a stolen session cookie?
  A: Act as that person for up to 7 days, or until they sign out. They get no GitHub token, because there is none. The worst case is an admin's cookie: create and delete services. That is why a delete needs the typed name and archives the repo instead of deleting it.
- Q: Tell me about a problem you debugged.
  A: The first launch from the website hung for 10 minutes at "healthy". The pod waited for its image, and one layer had stopped at 13.6 of 14.9 MB, because one download gets about 50 KB/s on my connection. The better question was why it downloaded those packages at all, when the last service had the same ones. I compared the layers of every image in the cluster: same size, different fingerprint each time.
- Q: And was your first fix right?
  A: No. I gave all files a fixed time, and two builds matched, so I called it done. Then the second of ten timed launches took 11 minutes. Its layer had the same 2428 files with the same content and times, but in another order: Docker lists files in one of two ways, depending on the machine. My CI check built both copies on one machine, so it could not see that. I stopped trying to rebuild the same layer, and now build it once and share it. The lesson: test a fix where it has to work, and repeat it more than twice.
- Q: How long does a launch take?
  A: Median 2 min 53 s, slowest 3 min 17 s, over 10 real launches in a row on my home connection. All 10 worked. More than half of it is GitHub testing, building, scanning and signing. They were API services without a database, started with the same request the form sends. I have no "before" time to compare with, so I don't claim one.
- Q: Why does the API serve the website? Your diagram had a web server.
  A: One image, one signature and one address, so no cross-site rules to get wrong. The price: a website change also restarts the API. With many users I would put the files on a CDN.

**Trade-offs and limits**
- The list of services asks again every 5 seconds. Simple, and fine for one laptop.
- Each open launch page asks the database once a second. For hundreds of viewers I would use Postgres `LISTEN/NOTIFY`.
- It only works on this laptop, because GitHub sends people back to `launchpad.localhost`. A public demo comes in Phase 8.
- The site has no HTTPS, so the cookie isn't marked `Secure`. It never leaves the laptop. On a real address it is marked by itself.

## Phase 4: Supply-chain security

**In plain words:** between a commit and a running container there are many places to slip something in. So the pipeline signs what it built, and the cluster itself refuses everything else. It doesn't matter who asks: Launchpad, Argo CD or a person with `kubectl`.

**Main ideas**
- **SBOM:** a list of every package inside an image, like the ingredients on food. When a new vulnerability is announced, you search the lists instead of opening every image. Syft writes it, and Cosign signs it and attaches it to the image's digest.
- **Keyless signing:** there is no private key to steal. GitHub vouches for the running workflow, Sigstore gives a certificate that is valid for minutes, and a public log records it. The certificate names the workflow: that name is what we trust.
- **Admission control:** every new pod passes the Kubernetes API. Kyverno is asked there, before anything is stored, and can say no.
- **Two rules.** `signed-by-launchpad`: the image has our workflow's signature and is named by digest. `safe-pods`: only the service's own image, no root, no extra rights, CPU and memory limits.
- **Signed is not enough:** the image of service A is properly signed too, but has no business in the namespace of service B. So each namespace may only run its own image.
- **The rules check the Rollout too, not only the pod.** A bad release is refused when Argo CD applies it, so the old version keeps running and the reason is in Argo CD and on the website.
- **Audit first, then enforce.** In audit mode Kyverno only reports. All 8 running objects passed, and only then did the rules start to refuse.

**Likely questions**
- Q: Launchpad already checks the signature before a deploy. Why check again?
  A: That check only covers deploys through Launchpad. Someone who can write to the GitOps repo goes around it. I tried exactly that with an unsigned image: refused after 8 seconds, and all 253 requests to the old version were answered.
- Q: What if Kyverno is down?
  A: Then no new pod starts in the service namespaces: it fails closed. Running pods stay. Other namespaces never ask Kyverno, so the cluster and Kyverno itself can always recover. I tested both, with Kyverno's pod deleted.
- Q: How do you know the rules work?
  A: `make policies` asks the real cluster to accept 1 good and 15 bad pods, as a dry run. Each bad pod is wrong in one way only. At first 4 of the 16 were refused by the wrong rule: a foreign image was stopped for being foreign, before anybody looked at its signature. So I published an unsigned and a wrongly signed image under the service's own name, to test the signature rule by itself.
- Q: Tell me about a problem you found.
  A: After my refusal test, the next good release hung. Argo CD was still retrying the refused commit and didn't look at newer ones, so the fix for a bad release had to wait: 24 minutes. One setting, `retry.refresh`, makes it retry with the newest commit. A good commit then arrived in 27 seconds. My first test had missed it, because it only went back to the version that was already running. The lesson: after testing that something is blocked, test that the next good thing gets through.
- Q: Does a signature mean the image is safe?
  A: No. It proves where the image comes from and that nobody changed it. Our pipeline would also sign bad code that someone merged. The scan catches known holes on the day of the build, not the ones found later.
- Q: What would an attacker still try?
  A: The GitOps repo and the shared workflow. Whoever can change those can change the rules or the thing we trust. On a team I would require a second person's review for both.

**Trade-offs and limits**
- One Kyverno pod, to save memory. On a real cluster: three.
- Kyverno remembers a checked image for a week. Without internet, an image it has never seen can't start.
- Kyverno 1.20.0 can't check which repo called our workflow. Launchpad does check it, but only for deploys through Launchpad.
- Debug containers (`kubectl debug`) are not covered. Only a cluster admin can add them.
- "Scanned" on the scorecard follows from the signature: the pipeline scans first and only then signs.

## Phase 5: Observability and rollback

**In plain words:** a developer who uses Launchpad never writes an alert or a dashboard. Their service has them from its first minute. If a release is bad at once, it is stopped by itself. If the fault shows later, one button puts the old version back.

**Main ideas**
- **Metrics, logs, alerts.** Metrics are numbers over time (Prometheus). Logs are what the program wrote (Loki). An alert is a question asked again and again, such as "do more than 5% of requests fail, for a minute?".
- **One chart for everybody.** The alerts, the goal and the dashboard are templates in the shared Helm chart. A new service gets them like it gets its limits.
- **A goal (SLO) and its error budget.** "99.5% of requests succeed" allows 0.5% to fail. That 0.5% is the budget. The alert doesn't fire at each failure, only when the budget is used up too fast.
- **Two nets for a bad release.** The canary catches what breaks under traffic in the first two minutes. Alerts and Roll back are for what shows later.
- **A rollback is a commit.** Launchpad writes the earlier image digest into the GitOps repo, and Argo CD does the rest. So Git still says what runs, and who changed it.
- **Fixed names.** The alerts are called the same for every service, and the labels say which one it is. The healer in Phase 6 can act on them without knowing any service.
- **The service map** shows what developers declare. When three services alert at once, it says where to look first.

**Likely questions**
- Q: Why did the canary not stop your first bad release?
  A: Because nobody called the broken page in those two minutes. The canary compares real answers, and without requests there is nothing to compare. I built that case on purpose: 95 seconds after people started to use the page, the alert fired, and I rolled back.
- Q: How long does a rollback take, and where does the time go?
  A: Between 95 and 148 seconds in four runs. In the first one, the change in the cluster took about 3 of them. Most of the rest was waiting for Argo CD, which looks at Git every one to two minutes. A webhook would make it faster, but GitHub can't reach my laptop. Going back to an older version also skips the canary, because it has already proven itself. My first test was a single run and said 95 seconds. Six more showed the real range, and that going forward again does get the canary.
- Q: Why not `kubectl argo rollouts undo`? That takes seconds.
  A: Git would still name the bad version, and Argo CD would put it back at the next sync. And nobody could see later who did it.
- Q: Doesn't Launchpad release the bad version again? It is still the newest build.
  A: It remembers which build it left. Only a newer push is released. The code in the repo stays as it is, so the page tells the developer to fix it there.
- Q: Tell me about a bug you found.
  A: The goal said "nothing to count yet" on a service that had traffic. The tool averages many short windows. In a quiet minute the share of failures is 0 divided by 0, which is "not a number", and one of those spoils the whole average. No unit test showed it, I saw it on the page. Now a window without traffic writes nothing at all.
- Q: Can one service's developer read another's logs?
  A: On this website yes, everybody who is signed in can read all of them. What they can't do is send their own query: the backend builds it, with the service's namespace in it, and quotes the search text.

**Trade-offs and limits**
- Alerts are shown on the website, but nobody gets a message. The healer listens from Phase 6 on.
- Prometheus here keeps two days, so the goal counts two days, not the usual 30.
- The goal is measured inside the service, so it doesn't see an outage: a service that is down counts nothing. Other alerts catch that. Measuring at the front door (Traefik) would be better.
- With little traffic one failure is a large share. A single error can set off the budget alert.
- The goal's average counts every five minutes the same, however many requests they had. That is how Sloth keeps the query cheap.
- A rollback changes the image only. It doesn't undo a change to the database.
- The charts are drawn by about 30 lines of our own code. More than one line per chart, or zooming, would be the point to take a library. Grafana has those already.

## Phase 6: Self-healing for any service

**In plain words:** my first project, Self-Heal, could repair one demo app whose names were written into the code. Now any service can be looked after, with one switch. The hard part was not the restart. It was knowing when to leave a service alone.

**Main ideas**
- **A contract instead of names in the code.** The alert says which service it is, and labels on that service say what the healer may do. The healer knows no service by name.
- **Four choices:** off, watch, ask me, auto-heal. Missing or wrong settings mean "watch".
- **Rights come and go with the switch.** The service's own chart creates a role that allows changing one named object in one namespace. Switched off, the role is gone.
- **Look for the cause first.** If `orders` breaks, `invoices` fails too, because it calls `orders`. Restarting `invoices` can't help. The healer follows "depends on" and waits for the one that is really broken.
- **Look again right before acting.** Between the alert and the repair somebody may have switched it to "watch".
- **Limits:** 10 minutes of rest after a repair, three repairs an hour for one service, six for all together. A repair that didn't help is not tried again for an hour.
- **Expectation first, then the test.** I wrote ten failures and the right answer for each before connecting anything, and committed that file. Then I measured the healer with only the changes it needed to connect. Only then did I improve it.

**Likely questions**
- Q: How good is it?
  A: Before the improvements it was right in 3 of 10 runs, after them in 27 of 30. Of the two unseen scenarios it got one right. All four misses had one cause, and repeated under fair conditions all four were right. I still publish 27 of 30. More important: before, it restarted a healthy service in 5 of 10 runs, after in none of 36.
- Q: What was that one cause?
  A: One scenario makes a repair fail on purpose. After that the healer leaves the service alone for an hour and calls a human. My test script didn't wait for that hour, so the next runs were refused. A test bug, but it showed a real limit: a different fault in that hour isn't repaired either. A better rule would remember which alert the fix didn't help against, or forget it once the service has been healthy for a while.
- Q: What did the first version do wrong?
  A: Almost always the same thing. It looked at one alert at a time, so it also restarted the healthy `invoices` when only `orders` was broken. That used up its hourly limit, and then it couldn't repair `orders` when it mattered (scenario 9).
- Q: Isn't a restart just hiding the problem?
  A: For the root cause, yes. It buys time while users get good answers again. That is why every repair is written down with its alert, and why it stops after one try that didn't help and calls a human.
- Q: What if the healer is hacked?
  A: It can restart or scale the services that opted in, and stop a new version. It can't read secrets, start another image or raise its own level: that is in Git. I asked the cluster for each of these.
- Q: Where is the AI in this?
  A: Fixed rules decide. The AI is optional and off for these services. It may explain and suggest, and a suggestion that differs from the rules needs a human's yes. All measured runs are without it, so that they can be repeated.
- Q: How do you know you didn't build it to pass your own test?
  A: Two scenarios stayed unseen until the end. That helps, but I wrote those too. A stranger's scenarios would be a better test.

**Trade-offs and limits**
- "Depends on" is declared by developers. If somebody forgets it, the healer restarts the wrong service, once.
- It needs an alert first, and that takes over a minute. Healing is not instant.
- After a repair that didn't help, the same fix is blocked on that service for an hour, also for a new and different fault.
- It can restart, add a pod, put a stuck job back and stop a bad release. It can't repair a database.
- Its changes are merged into Self-Heal, but two copies run: one for Launchpad's services, one for Self-Heal's demo. The demo's copy used to restart a healthy neighbour. Since 2026-12-24 it also looks for the cause next door first, but only for the `frontend`, which needs the `api`.

## Phase 7: A copy for each pull request

**In plain words:** you change some code and open a pull request. A few minutes later there is a running copy with your change, at its own address, with its own test data. Whoever reviews can click instead of imagine. When the pull request is closed, the copy is gone.

**Main ideas**
- **Compare and correct, not a list of steps.** Creating a service is a saved list of steps. A preview is simpler: every few seconds the worker asks "what should be there, and what is there?" and does one bit. This is called a reconcile loop, and it is how Kubernetes itself works. It can be killed anywhere, because it never needs to remember where it was.
- **The same path as a real release.** The same workflow, scan and signature, and a commit to the GitOps repo. So a preview tests the real thing.
- **One signature, two meanings.** The certificate says whether the image was built from `main` or from a pull request. Only previews may run the second kind.
- **Separated.** Its own namespace, passwords and stores. The network rules keep it away from the real services.
- **Limits.** Two at once and 24 hours each. Without limits, forgotten previews are what fills a cluster.

**Likely questions**
- Q: Why no previews for forks?
  A: Anybody can fork a public repo and open a pull request. A preview would run a stranger's code on my laptop. GitHub also gives such a build no right to publish an image.
- Q: Argo CD has a pull request generator. Why your own?
  A: It only knows the commit. It would deploy a tag before the image exists, without looking at the signature, and it has no limit and no age. That matters on 16 GB. On a big cluster I would try the generator first. ADR 10 has the comparison.
- Q: How long does it take?
  A: 215, 200 and 181 seconds in the three runs I timed, from opening or pushing to ready. About half is the build. Then come Argo CD, which looks every minute or two, and the start of the database.
- Q: How did you test that it is removed after 24 hours?
  A: I moved its start time in the database back by 24 hours. 26 seconds later it had ended. That tests the rule, not a real day.
- Q: Tell me about a bug you found.
  A: The page said "failed: signature refused" for half a minute and then it worked. The build pushes the image, then lists its packages, then signs it. My worker looked in between. Unit tests couldn't show it, because my pretend registry had image and signature at the same moment. Now the worker doesn't judge while the build runs.

**Trade-offs and limits**
- The address works only on my laptop, so a reviewer elsewhere can't click it. That is the price of "local only".
- The comment is written when the image is ready, not when the copy is. GitHub can't see my cluster.
- A preview can't call other services, so a change across two services can't be tried together.
- The test data is one line in the template. Real test data is the work of each team.

## Phase 8: Launch

**In plain words:** somebody who has never met me should understand the project in a minute, and be able to click through it without my laptop being on.

**Main ideas**
- **The demo is the real website with recorded answers.** Instead of asking a server, it reads one file. So it can't break anything, and it holds nothing secret. A banner says it is sample data.
- **A script records it and refuses to write** if something looks like a password or a token.
- **End-to-end tests** click through the website in a real browser, with the real API, worker and database. Only GitHub and the cluster are stand-ins.
- **A threat model** asks "what if somebody gets this one thing?": a session, a service's repo, a log line, a key.

**Likely questions**
- Q: Why not put the real platform online?
  A: It would cost money, and it can create repos and run code. A recording shows the same thing for free and without the risk.
- Q: What did the browser tests find?
  A: In the demo nobody could press Create, because the recording had all three places taken. Every unit test was green.
- Q: What is the most valuable thing for an attacker?
  A: The GitHub App's key. With it you can change the GitOps repo, and so the rules of the cluster as well. That is why only the worker has it, and not the part that talks to browsers.

**Trade-offs and limits**
- The demo shows one moment. Its times are moved so that it looks recent, and the replayed launch runs eight times faster. When it ends, it shows the real durations.
- The browser tests use a pretend GitHub, so they don't notice when the real one changes. The live runs in `docs/evidence/` cover that.
