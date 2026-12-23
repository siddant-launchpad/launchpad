# Interview notes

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
