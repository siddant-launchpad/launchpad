# Demo video: script

About 2 minutes. Two scenes: create a service from the form, then try to sneak in an unsigned image.

## Before you record

1. Start everything, and wait until every app says Synced and Healthy:

   ```bash
   make up && make status
   ```

2. **Free a place.** Launchpad allows three services. Delete one you don't need on its Settings tab, for example `tickets`. This removes its data and archives its GitHub repo.
3. **Pick a name for each take.** A used name can't be used again. `invoices` and `bookings` were free on 24 December 2026. After a bad take, delete that service and use the next name.
4. Sign in at http://launchpad.localhost. Your account name is on the page, that is fine. Close other tabs, and hide bookmarks and notifications.
5. Browser at 1280 x 800, terminal with a big font. Don't show `~/.config/launchpad`: it holds the API token.
6. Practise scene 2 once. It changes nothing.

## Scene 1: from a form to a running service (about 70 s)

| On the screen | Say |
|---|---|
| My services | "This is Launchpad. A developer can launch a service here without knowing Kubernetes. It all runs on my laptop, with free tools." |
| Create. Choose **Python API**, type `invoices`. Point at "What will be created" | "I pick a template and a name. On the right I see exactly what I'll get: a repo, a pipeline, a signed image and its own namespace." |
| Click **Create service**. The first steps light up | "Every light is a real step. It just made a GitHub repo and pushed the starter code." |
| **Refresh the page** | "I can refresh. The launch is saved in Postgres, so even a crash of the worker doesn't lose it." |
| The build with Test, Build, Scan, Push, SBOM, Sign. Open **Build on GitHub** for a moment, then go back. **Cut the wait here**, and keep the clock on the page in view | "GitHub tests it, scans it, lists its packages and signs it. I've cut the wait: the clock shows the real time. In ten test launches the median was just under three minutes." |
| Healthy. Click **See invoices**, then **Open invoices** | "And it's live." |

## Scene 2: an image nobody signed (about 40 s)

| On the screen | Say |
|---|---|
| Terminal. Paste the command below, don't run it yet | "Now I'm an attacker with full access to the cluster. I go around Launchpad and put an unsigned image into the orders service." |
| Run it. Point at "not signed by Launchpad's build workflow" | "The cluster refuses it. It only runs images signed by my build workflow, and there is no key to steal: the identity comes from GitHub." |
| Run `curl http://orders.localhost` | "The old version never stopped." |
| Security page | "And here every service shows what is proven about it, and how to close each gap." |

```bash
kubectl --context kind-self-heal -n svc-orders patch rollout orders --type=json -p '[{"op":"replace","path":"/spec/template/spec/containers/0/image","value":"ghcr.io/siddant-launchpad/orders@sha256:6a574d4124812a578b79cefe3e0cba76a430b7a0fadb746a94f7b509d4a8a797"}]'
```

## End (about 10 s)

| On the screen | Say |
|---|---|
| The README's "Not built yet" | "Next come dashboards, rollback and self-healing. The code, the results and what went wrong are all in the repo." |

## If something goes wrong

- **A step stays on "waiting":** the page says why. A slow download can hold up "Healthy". Keep recording, or start again with the next name.
- **Someone asks "full access, so couldn't you just switch the rule off?"** Yes. A cluster admin can, and so can anyone who may change the GitOps repo. The rule stops mistakes, a stolen pipeline and every normal user, not the owner of the cluster.
- **"no matches" or "connection refused" from kubectl:** the cluster is still starting. Run `make status`.
