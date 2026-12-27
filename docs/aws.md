# Launchpad on AWS

**Status: ready, not deployed.** Everything below is written and tested as far as that is possible without AWS. Nothing has been created there.

## How it fits together

Launchpad runs beside Self-Heal on one server, as it does on the laptop. [Self-Heal's Terraform](https://github.com/siddanthosalli99/Self-Heal/tree/main/infra/terraform) makes that server (EC2 with k3s, 2 CPUs, 8 GB). [infra/aws](../infra/aws/main.tf) adds only the web addresses.

```mermaid
flowchart LR
    you([Browser]) -->|HTTPS| a[CloudFront: launchpad] & b[CloudFront: services]
    a & b -->|private way into the VPC| node[Port 80 of the node: Traefik]
    node --> web[Launchpad]
    node --> svc["Services, at /name"]
```

| On the laptop | On AWS |
|---|---|
| `http://launchpad.localhost` | `https://<one>.cloudfront.net` |
| `http://orders.localhost` | `https://<another>.cloudfront.net/orders` |
| `http://orders-pr-7.localhost` | `https://<another>.cloudfront.net/orders-pr-7` |
| `main` of launchpad-gitops | the branch `aws` of launchpad-gitops |

- **Two addresses,** because services run other people's code. On Launchpad's own address, a page of a service could use your session.
- **A branch of its own,** because the Launchpad on the laptop writes to `main`. Both can run at the same time. The one on AWS starts without services, and a name used on one can't be used on the other: the GitHub repo is taken.
- **No domain, load balancer or open web port.** Only these two CloudFront addresses can reach the node.

## Deploy

You need `aws`, the Session Manager plugin, `terraform`, `kubectl`, `helm`, `jq` and Docker, and `~/.config/self-heal/sealing-key.json`. That key opens the encrypted secrets in Git, so no secret has to be made again.

1. **Push** the AWS changes to `main` of this repo, and wait until its `ci` run is green. It builds and signs the image.
2. **Sign in:** `aws login --region ap-south-1`.
3. **The server,** in `../Self-Heal`: `make cloud-bootstrap` (once per account), then `make cloud-public`. **This is what costs money:** about $1.40 of credits a day, by Self-Heal's estimate.
4. **The tunnel,** in `../Self-Heal`, in a terminal of its own: `make cloud-connect`. Leave it running.
5. **Self-Heal's platform,** in `../Self-Heal`: `make gitops CTX=self-heal-cloud`. Wait until its apps are healthy.
6. **The addresses,** here: `make cloud-up`. It shows the plan and asks. AWS can take 15 minutes. Note the address of `launchpad` that it prints.
7. **Sign-in:** open the settings of the GitHub App `launchpad-siddant` and add a callback URL: `https://<launchpad address>/api/auth/callback`. Keep the one for the laptop.
8. **What runs there,** here: `make cloud-gitops`. It takes the newest image, checks its signature, shows the change and asks before it pushes.
9. **Start:** `make cloud-start`, then `make cloud-status` until everything is healthy.
10. **Check:** open the address, sign in, create a service, open it, delete it.

**A new version:** push to `main`, wait for `ci`, then `make cloud-gitops` again.

## Take it down

**The order matters.** CloudFront has a network card in Self-Heal's network, which can't be deleted before it.

1. Here: `make cloud-down`
2. In `../Self-Heal`: `make cloud-down`

The database and the services' data are on the server's disk and go with it. The GitHub repos stay.

## Good to know

- **Self-Heal's server sleeps from 22:00 to 10:00 India time.** Launchpad then answers with an error from CloudFront. It isn't started any more after 7 March 2027.
- **Not `make cloud-up` in Self-Heal:** that server deletes itself after 8 hours, and the addresses here would point to nothing.
- **If Self-Heal's server is replaced,** run `make cloud-down` here before, and all steps from 6 again after. The addresses change.
- **Anyone with a GitHub account can sign in as a viewer** and read logs, metrics and the activity log. Only the people in `ROLES` (`launchpad-gitops/platform/launchpad/backend.yaml`) can change something.
- **A service's `/docs` page doesn't load** behind a path: it looks for its description at the wrong address. The API itself works. The same is true for a service whose pages link to `/something`.

## What is tested, and what is not

| Tested on 2026-12-28 | How |
|---|---|
| The Terraform code | `make cloud-test`, with a mocked AWS |
| The configuration for AWS | Written by `infra/cloud-gitops.py` and run in a throwaway k3s v1.37.4, the version of the server: website, API, database, sign-in link, a service under its path, and the fence against other pods. The service was a stand-in |
| The worker on its own branch | Backend test: the stand-in for GitHub refuses any other branch |
| Finding the image and checking its signature | Against the real registry |

**Not tested, because it needs AWS:** CloudFront's private way to a server in a public subnet (AWS describes it for private ones), whether the free plan of the account allows it, a full start of Argo CD, Kyverno and the rest on an empty cluster, and whether 8 GB is enough. On the laptop, both projects together with three services need about 5.2 GB.
