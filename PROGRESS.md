# Progress

## Session 1: 2026-12-23 (Phase 0, in progress)

### Done
- Section 3 of `CLAUDE.md` checked against the Self-Heal code and the live cluster: still true. All 13 Self-Heal apps Synced and Healthy.
- Resting use recorded in `docs/evidence/phase0/baseline.txt`: the cluster node uses about 4.3 GiB of RAM and 53-86% of one CPU core. The laptop had 4.8 GB available.
- Early checks: answered from the docs, 1 to 4 not proven live yet (`docs/evidence/phase0/early-checks.md`).
- The `siddant-launchpad` organisation exists (free plan).
- Written and checked locally: Terraform for the two repos (plan: 6 to add), Argo CD project and root Application, Gateway API, Traefik, test page, Makefile.

### Not done
- Nothing is on GitHub or in the cluster yet. Phase 0's "Done when" is not met.

### Next
1. Create the two repos with Terraform, push, `make up`.
2. Prove: a commit changes the page, Self-Heal is still healthy, and the page can't be opened from another device on the Wi-Fi.
3. GitHub App, then early checks 1 to 4 live.

### Decisions
- **An Argo CD project fences Launchpad in:** its Applications can't deploy into Self-Heal's namespaces by accident.
- **The GitHub App is installed on `launchpad-gitops` only, plus the repos it creates.** It can't touch `launchpad`, so a stolen App key can't change the workflow that signs images.
- **Terraform uses the `gh` login.** No token is stored.
- **Port 443 is reserved but serves nothing yet.** Browsers treat `*.localhost` as secure without HTTPS.
- **`make stop` pauses Self-Heal too,** because both share one node.

### Problems and how they were solved
- kind publishes ports 80 and 443 on every network interface, so anyone on the same Wi-Fi could have opened Launchpad. A NetworkPolicy accepts only the kind network (172.18.0.0/16). Still to be proven live.
- Traefik's CRD chart is behind Traefik itself (Gateway API 1.5.1, needs 1.7.0): the official file is used.
- Terraform's provider download timed out twice (flaky network). Retrying worked.

### To decide later
- **Phase 2 needs one change in Self-Heal:** its `platform/argocd/values.yaml` sets `applicationSet: { replicas: 0 }`. Launchpad's design needs 1. Ask first.
- **RAM is the main risk.** About 1.8 GB is left above the 3 GB floor for Postgres, the API, the worker, Kyverno and three demo services.
