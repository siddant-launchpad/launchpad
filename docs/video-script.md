# Demo video: script

About 3 minutes, five scenes: create a service, open a preview, block an unsigned image, break a service, watch it heal.

## Before you record

1. Start everything, and wait until every app says Synced and Healthy:

   ```bash
   make up && make status
   ```

2. **Free a place.** Launchpad allows three services, so scene 1 needs a free one. Delete `invoices` on its Settings tab, for example. This removes its data and archives its GitHub repo. A used name can't be used again: take a new one, such as `bookings`.
3. **Prepare the preview** (scene 2), about 5 minutes before: open a small pull request on `orders`, and wait until it is Ready on the Previews page.
4. **Protection of `orders`:** the Protection tab says "Protected: Auto-heal", and nothing was repaired in the last 10 minutes. The healer rests that long after each repair.
5. Sign in at http://launchpad.localhost. Your account name is on the page, that is fine. Close other tabs, and hide bookmarks and notifications.
6. Browser at 1280 x 800, terminal with a big font. Don't show `~/.config/launchpad`: it holds the API token.
7. Practise scenes 3 and 4 once. After scene 4 the Metrics tab of `orders` shows an error budget warning for up to 6 hours. That is right, the test did use up the budget, but don't open that tab in the video. "Healthy" stays correct.
8. The error budgets and the AI remember recent faults and releases. Don't deploy anything in the 15 minutes before.

## Scene 1: from a form to a running service (about 70 s)

| On the screen | Say |
|---|---|
| My services | "This is Launchpad. A developer can launch a service here without knowing Kubernetes. It all runs on my laptop, with free tools." |
| Create. Choose **Python API**, type `bookings`. Point at "What will be created" | "I pick a template and a name. On the right I see exactly what I'll get: a repo, a pipeline, a signed image and its own namespace." |
| Click **Create service**. The first steps light up | "Every light is a real step. It just made a GitHub repo and pushed the starter code." |
| **Refresh the page** | "I can refresh. The launch is saved in Postgres, so even a crash of the worker doesn't lose it." |
| The build with Test, Build, Scan, Push, SBOM, Sign. Open **Build on GitHub** for a moment, then go back. **Cut the wait here**, and keep the clock on the page in view | "GitHub tests it, scans it, lists its packages and signs it. I've cut the wait: the clock shows the real time. In ten test launches the median was just under three minutes." |
| Healthy. Click **See bookings**, then **Open bookings** | "And it's live." |

## Scene 2: a pull request with its own copy (about 25 s)

| On the screen | Say |
|---|---|
| The pull request on GitHub. Point at the comment with the address | "Every pull request gets its own temporary copy. The build says where." |
| Previews, then **Open** | "It has its own address, its own database and test data. It can't reach the real services. When the pull request is closed, all of it is gone." |

## Scene 3: an image nobody signed (about 30 s)

| On the screen | Say |
|---|---|
| Terminal. Paste the command below, don't run it yet | "Now I'm an attacker with full access to the cluster. I go around Launchpad and put an unsigned image into the orders service." |
| Run it. Point at "not signed by Launchpad's build workflow" | "The cluster refuses it. It only runs images signed by my build workflow, and there is no key to steal: the identity comes from GitHub." |
| Run `curl http://orders.localhost` | "The old version never stopped." |

```bash
kubectl --context kind-self-heal -n svc-orders patch rollout orders --type=json -p '[{"op":"replace","path":"/spec/template/spec/containers/0/image","value":"ghcr.io/siddant-launchpad/orders@sha256:6a574d4124812a578b79cefe3e0cba76a430b7a0fadb746a94f7b509d4a8a797"}]'
```

## Scenes 4 and 5: break it, and watch it heal (about 60 s)

| On the screen | Say |
|---|---|
| `orders`, Protection. Point at the four levels | "One switch lets my first project, Self-Heal, look after this service: only watch, ask me, or repair." |
| **Test protection**, "Half of the answers are errors" | "Now I break it for real. Half of all requests fail from this moment on." |
| The steps light up. **Cut the wait here:** the alert takes about a minute and a half | "Prometheus has to be sure, so the alert takes over a minute. I've cut that." |
| Incidents, open the newest one | "Here is the whole story: the alert, the decision, the restart, and the check that it really helped." |
| Service map, with `invoices` next to it (only if you kept it) | "`invoices` needs `orders` and failed too. The healer left it alone, because the cause was next door." |

## End (about 10 s)

| On the screen | Say |
|---|---|
| The results in the README | "Every number here comes from a recorded run, failures included. There's a public demo you can click through. Thanks for watching." |

## If something goes wrong

- **A step stays on "waiting":** the page says why. A slow download can hold up "Healthy". Keep recording, or start again with the next name.
- **Someone asks "full access, so couldn't you just switch the rule off?"** Yes. A cluster admin can, and so can anyone who may change the GitOps repo. The rule stops mistakes, a stolen pipeline and every normal user, not the owner of the cluster.
- **"no matches" or "connection refused" from kubectl:** the cluster is still starting. Run `make status`.
- **The healer does nothing in scene 4:** it repaired this service less than 10 minutes ago, or three times in the last hour. The incident says so. Wait, or use the other fault.
