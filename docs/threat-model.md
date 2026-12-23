# Threat model

What an attacker could do with one foothold in Launchpad, what stops them, and what doesn't. One page on purpose. Checked against the code and the running cluster on 2026-12-24.

**What is worth protecting:** the right to run code in the cluster, the right to change `launchpad-gitops`, and the data of the services.

## 1. A stolen session

Somebody has the cookie of a person who is signed in.

| They can | They can't |
|---|---|
| Everything that person's role allows: a viewer reads, a developer changes their own services, an admin changes all of them | Read the cookie from a script in the page: it is HttpOnly, and the page may load only its own files (CSP) |
| Read the logs of all services. Every role can | Use it from another website: a change must come from Launchpad's own address |
| Delete a service, by typing its name | Get a GitHub token. Launchpad throws it away right after the sign-in |
| Break a service with "Test protection", for at most 9 minutes | Raise their role: it is a setting of the server, looked up on every request |

**What helps:** sessions end after 7 days, signing out ends one at once, the database keeps only a hash of the key, and Activity shows who did what. **Left over:** there is no second factor and no "sign out everywhere". On this laptop there is no HTTPS either.

## 2. A malicious service repo

Somebody can push to the repo of one service, or its owner is the attacker.

| They can | They can't |
|---|---|
| Ship any code for that service, properly signed | Skip the scan or the signature: both are in a shared workflow that their repo only calls. Their own workflow can publish an image, but the cluster refuses it |
| Use CPU and memory up to the service's limits | Reach the Kubernetes API, other services' databases, or the home network: the network fence blocks it |
| Call the public port of other services | Run as root, privileged, or with the node's disk: refused by Kyverno |
| Send data to the internet | Raise their own healing level or limits: only the GitOps repo decides |
| Open a pull request that starts a preview | Get real passwords or data into it. A pull request from a fork starts nothing |

**Left over:** a signature proves the origin, not good intentions. The scan finds known holes, not a back door. On a team, `main` should need a second person's review.

## 3. A poisoned log line

A service writes text into its logs that is meant for somebody else: a script for the browser, or instructions for the AI.

| Aimed at | What happens |
|---|---|
| The website | It is shown as text. The page never treats it as HTML, and a line that isn't text doesn't break it |
| The search in the logs | The search text is quoted, so it can't become a query |
| The AI adviser | It may believe the lie. It can only choose from the list of fixes, and only for this service or one it needs. If it chooses something the fixed rules wouldn't, a human has to say yes |
| The healer | It never reads logs. It acts on alerts, and asks Prometheus itself whether the alert is real |

**Left over:** a service can fake its own metrics, and so get itself restarted, at most 3 times an hour. If the AI is switched on for a service, its logs go to a cloud model.

## 4. The keys

| Key | What it opens | Where it is |
|---|---|---|
| The GitHub App's key | `launchpad-gitops` and all service repos. **With it, the rules of the cluster can be changed too** | In the worker's pod only. The API, which talks to browsers, doesn't have it |
| The healer's token | Reading incidents and answering its questions | The API and the worker |
| Sealed Secrets' key | Every password in the GitOps repo | In the cluster, with a copy that the owner keeps |

The App's key is the most valuable thing here. That is why the part that answers requests from outside doesn't hold it, and why the App has no access to the repo with the signing workflow.

## Not covered

Attacks on GitHub, Sigstore or the laptop itself. Somebody who is admin of the cluster. Denial of service: it is one laptop.
