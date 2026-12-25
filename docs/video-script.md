# Demo video: run sheet

About 4 minutes without the waits. Six scenes: the idea, create a service, a pull request with its own copy, block an unsigned image, break a service and watch it heal, the end.

Recording takes about 15 minutes. At each wait, click **Pause Recording** in OBS and resume when it is over. The clock on the page still shows the real time.

---

## Part A: set up

### A1. The day before, or at least one hour before

1. Start everything. Every app must say `Synced` and `Healthy`:

   ```bash
   cd ~/Desktop/LaunchPad && make up && make status
   ```

2. **Sign in** at http://launchpad.localhost with **Sign in with GitHub**. The top right must show your name and **Admin**. The login lasts 7 days.
3. **Free a place.** Launchpad allows three services, and all three places are taken. Open http://launchpad.localhost/services/ratings/settings, type `ratings`, click **Delete ratings**.
   - This can't be undone: its repo is archived, and the name can't be used again. It has no stored data.
   - The form only notices a used name after you click Create. So don't type `ratings` in the video.
   - Don't delete `orders` or `invoices`. Scenes 3 to 5 need them.
4. **Rehearse scene 5 once**, then wait. The healer rests 10 minutes after each repair of a service, and repairs it at most three times an hour.

### A2. 15 minutes before: open the pull request for scene 3

It needs about 4 minutes to be ready. Run these one by one:

```bash
gh repo clone siddant-launchpad/orders ~/orders-demo && cd ~/orders-demo && git switch -c new-message
```

```bash
sed -i 's/"service": SERVICE, "visits"/"service": SERVICE, "message": "new version", "visits"/' main.py && git diff
```

```bash
git commit -am "Add a message to the home page" && git push -u origin new-message
```

```bash
gh pr create --title "Add a message to the home page" --body "Try it in the preview."
```

Wait until http://launchpad.localhost/previews says **Ready**. Don't merge the pull request.

### A3. Browser tabs, in this order

Window about 1280 x 800, bookmarks hidden, notifications off, every other tab closed.

| Tab | Address | For scene |
|---|---|---|
| 1 | http://launchpad.localhost/services | 1, 2, 5 |
| 2 | The pull request on GitHub (`gh pr create` printed its address) | 3 |
| 3 | http://launchpad.localhost/previews | 3 |
| 4 | http://launchpad.localhost/services/orders/protection | 5 |
| 5 | http://localhost:3000/d/svc-orders (Grafana, last 15 minutes) | 5 |
| 6 | https://github.com/siddant-launchpad/launchpad#results | 6 |
| 7 | https://siddant-launchpad.github.io/launchpad/ | 6 |

### A4. Terminals

**Terminal 1, on the screen in scene 4.** Big font, nothing else in it:

```bash
cd ~/Desktop/LaunchPad && clear
```

**Terminal 2, never on the screen.** It plays the users of `invoices`. Without it `invoices` has no visitors, so it raises no alert in scene 5. Start it now, and leave it running until the end:

```bash
while true; do curl -s -o /dev/null -m 8 http://invoices.localhost/orders; sleep 0.5; done
```

**Terminal 3, never on the screen.** Grafana, user `admin`. Leave it running:

```bash
cd ~/Desktop/LaunchPad && make grafana
```

### A5. Right before you press record

- [ ] `make status`: everything `Synced` and `Healthy`, and at least 3 GB of RAM available
- [ ] Previews says **Ready**
- [ ] The Protection tab of `orders` says **Protected: Auto-heal**, and its last incident is more than 10 minutes old
- [ ] My services shows two services, `orders` and `invoices`, both healthy
- [ ] Terminals 2 and 3 are running, and Grafana is signed in
- [ ] Never show `~/.config/launchpad`: it holds the API token

---

## Part B: record

### Scene 1: the idea (15 s)

**Screen:** tab 1, My services.

> "This is Launchpad. A developer can launch and run a service here without knowing Kubernetes. It all runs on my laptop, with free tools."

### Scene 2: from a form to a running service (70 s)

| Do | Say |
|---|---|
| Menu **Create**, then **Python API** | "I pick a template." |
| Type `comments`. Point at **What will be created** | "I give it a name. On the right I see exactly what I'll get: a GitHub repo, a pipeline, a signed image, and its own namespace." |
| Click **Create comments** | "Every light on this page is a real step. It just made a GitHub repo and pushed the starter code." |
| **Refresh the page** (F5) | "I can refresh. The launch is saved in Postgres, so even a crash doesn't lose it." |
| Point at the small steps under **Build** | "GitHub now tests it, scans it, lists its packages and signs it." |
| Click **Build on GitHub**, show it, and go back. Then **pause OBS for about 3 minutes.** Keep the clock on the page in view | "I've cut the wait. The clock shows the real time. In ten test launches the median was just under three minutes." |
| All steps are green. Click **See comments**, then **Open comments** | "And it's live, with its own address, alerts and a dashboard." |

### Scene 3: a pull request with its own copy (25 s)

| Do | Say |
|---|---|
| Tab 2, the pull request. Scroll to the **Preview** comment | "Every pull request gets its own temporary copy. The build says where." |
| Tab 3, Previews. Click **Open** | "Here is the change, live, before anyone merges it. You see the new message, and `preview: true`." |
| Stay on that page | "It has its own database with test data. When the pull request is closed, all of it is gone." |

### Scene 4: an image nobody signed (30 s)

**Screen:** terminal 1. Paste this, but don't press Enter yet:

```bash
kubectl --context kind-self-heal -n svc-orders patch rollout orders --type=json -p '[{"op":"replace","path":"/spec/template/spec/containers/0/image","value":"ghcr.io/siddant-launchpad/orders@sha256:6a574d4124812a578b79cefe3e0cba76a430b7a0fadb746a94f7b509d4a8a797"}]'
```

> "Now I'm an attacker with access to the cluster. I go around Launchpad and put an unsigned image into the orders service."

**Press Enter.** Point at `Refused: this image is not signed by Launchpad's build workflow`.

> "The cluster refuses it. It only runs images signed by my build workflow, and there is no key to steal: the identity comes from GitHub."

Then run:

```bash
curl http://orders.localhost
```

> "And the real version never stopped."

### Scene 5: break it, and watch it heal (60 s)

| Do | Say |
|---|---|
| Tab 4, Protection of `orders`. Point at **Off, Watch, Ask me, Auto-heal** | "One switch lets my first project, Self-Heal, look after this service: only watch, ask me first, or repair by itself." |
| Scroll to **Test protection**. Choose **Half of the answers are errors**. Click **Test protection**, then **Break it now** | "Now I break it for real. From this moment, half of all requests fail." |
| The steps **Break, Noticed, Repaired, Clean up**. **Pause OBS until Noticed is done**, about 1.5 minutes | "Prometheus wants to be sure, so the alert takes about a minute and a half. I've cut that." |
| Tab 5, Grafana. Point at **Failed requests** | "Here is the fault: half of the requests fail, far above the 5% limit." |
| Tab 4. **Pause OBS until all steps are green**, about 2 minutes | "The healer has restarted it, and now it checks that the problem stays gone." |
| All green. Menu **Activity**, then **Incidents**. Point at the newest one of `orders` | "Here is the whole story: the alert, the decision, the restart, and the check that it really helped." |
| Point at the one of `invoices` next to it | "`invoices` failed too, but only because it needs `orders`. The healer understood that, and left it alone." |

### Scene 6: the end (15 s)

| Do | Say |
|---|---|
| Tab 6, the results in the README | "Every number here comes from a recorded run, failures included. In the healing tests, 27 of 30 runs were right, and the README explains the misses." |
| Tab 7, the public demo | "There's a demo you can click through yourself. The link is below. Thanks for watching." |

---

## Part C: afterwards

1. Terminals 2 and 3: press `Ctrl+C`.
2. Close the pull request. Its copy is gone after about 80 seconds:

   ```bash
   cd ~/orders-demo && gh pr close new-message --delete-branch
   ```

3. Before you upload, watch it once and look for a token, an email address or a private tab.

## If something goes wrong

| What you see | What to do |
|---|---|
| Create says "All 3 places are taken" | You skipped step A1.3 |
| A launch step stays on "waiting" | The page says why. Mostly it is a slow download. Pause OBS until it goes on |
| A launch failed, and you want another try | Delete `comments` first if it is on the list. Then take a new name, such as `feedback`. A used name can't be used again |
| "connection refused" from `kubectl` | The cluster is still starting. Run `make status` |
| The healer does nothing in scene 5 | It repaired `orders` less than 10 minutes ago, or three times in the last hour. The incident says so. Wait, then try again |
| No incident of `invoices` | Terminal 2 wasn't running. Leave that sentence out |
| Incidents of `demo/api` that say "Needs a human" | They come from recording the Self-Heal video. Launchpad's healer only watches that app. Point at `orders` instead |
| Metrics of `orders` shows an error budget warning | Right after a fault test, for up to 6 hours. Don't open that tab in the video |

**If someone asks "with full access, couldn't you just switch the rule off?"** Yes. A cluster admin can, and so can anyone who may change the GitOps repo. The rule stops mistakes, a stolen pipeline and every normal user, not the owner of the cluster.
