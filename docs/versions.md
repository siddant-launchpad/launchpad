# Pinned versions

Recorded 2026-12-23. Tools shared with Self-Heal follow its `docs/versions.md` (kind, Kubernetes 1.37.0, Argo CD 3.6.6, Argo Rollouts 1.11.0, Sealed Secrets 0.41.2, Prometheus stack, Loki, Alloy).

| Item | Version | Where it is pinned |
|---|---|---|
| Terraform | 1.16.x (1.16.1 used) | `infra/github/main.tf` |
| Terraform provider `integrations/github` | 6.13.0 | `infra/github/main.tf`, checksums in `.terraform.lock.hcl` |
| Gateway API definitions | v1.7.0, standard channel, sha256 `4e2602c4cbe1afbc394d86f4ac6522e1a5263b01133bba1e40a6d1a549e753a1` | copied into `launchpad-gitops/platform/gateway-api/` |
| Traefik chart | 43.3.1 | `launchpad-gitops/apps/traefik.yaml` |
| Traefik | v3.8.3 `sha256:1b619d8d…` | same file |
| `nginxinc/nginx-unprivileged` (test page) | 1.30.6-alpine `sha256:f5116ed4…` | `launchpad-gitops/platform/launchpad/web.yaml` |

Notes
- **Traefik 3.8 needs Gateway API 1.7.0.** The `traefik-crds` 1.18.0 chart still ships 1.5.1, so we use the official release file.
- **Traefik 3.8.3, not the chart's default 3.8.2:** 3.8.3 (2026-12-17) fixes security advisories, one rated high (GHSA-jh7r-pf92-7jp8).
