# Pinned versions

Recorded 2026-12-23. Tools shared with Self-Heal follow its `docs/versions.md` (kind, Kubernetes 1.37.0, Argo CD 3.6.6, Argo Rollouts 1.11.0, Sealed Secrets 0.41.2, Prometheus stack, Loki, Alloy).

| Item | Version | Where it is pinned |
|---|---|---|
| Terraform | 1.16.x (1.16.1 used) | `infra/github/main.tf` |
| Terraform provider `integrations/github` | 6.13.0 | `infra/github/main.tf`, checksums in `.terraform.lock.hcl` |
| Terraform provider `hashicorp/aws` | 6.75.0, the same as Self-Heal | `infra/aws/main.tf`, checksums in `.terraform.lock.hcl` |
| Gateway API definitions | v1.7.0, standard channel, sha256 `4e2602c4cbe1afbc394d86f4ac6522e1a5263b01133bba1e40a6d1a549e753a1` | copied into `launchpad-gitops/platform/gateway-api/` |
| Traefik chart | 43.3.1 | `launchpad-gitops/apps/traefik.yaml` |
| Traefik | v3.8.3 `sha256:1b619d8d…` | same file |
| Python base image | 3.14-slim `sha256:f184ac05…` | `templates/base.Dockerfile`, `backend/Dockerfile` |
| Shared base image of every service (`python-base`) | `sha256:32f011ac…`, built by `base.yml` from commit `34a25cc` | `templates/shared/Dockerfile` |
| Python packages | fastapi 0.168.4, uvicorn 0.58.0, psycopg 3.3.10, redis 8.2.1 and the packages they need | `templates/*/requirements*.txt` |
| Backend packages | fastapi 0.168.4, SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.11, httpx 0.29.0, PyJWT 2.15.1 and the packages they need | `backend/requirements.txt` |
| Backend test packages | pytest 9.2.0, pytest-xdist 3.9.0 (runs tests side by side), ruff 0.17.8 | `backend/requirements-dev.txt` |
| Website | React 19.3.1, TanStack Query 5.108.9 and Router 1.172.0, React Flow (`@xyflow/react`) 13.1.0, cmdk 1.1.1, Tailwind CSS 4.3.5, Vite 8.4.5, TypeScript 7.1.2, Vitest 5.1.2 | `web/package.json`, everything else in `web/package-lock.json` |
| Fonts | Instrument Sans and JetBrains Mono, Fontsource 5.3.1 (SIL Open Font License) | `web/package.json` |
| Node (only builds the website) | 24-alpine `sha256:deb5d667…` | `backend/Dockerfile` |
| Cosign / kubeseal inside the backend image | v3.1.7 `sha256:14c59b6b…` / 0.41.2 `sha256:6697225a…` (the Sealed Secrets project's own image) | `backend/Dockerfile` |
| Launchpad's own image | by digest | `launchpad-gitops/platform/launchpad/kustomization.yaml` |
| Postgres / Valkey | 18-alpine `sha256:8b91ad9f…` / 9-alpine `sha256:ae04a502…` | `charts/service/values.yaml` |
| actions/checkout, setup-python, setup-node | v7.0.1, v7.1.0, v7.2.0 | `.github/workflows/`, by commit SHA |
| aquasecurity/trivy-action | v0.36.0 | `.github/workflows/service.yml`, by commit SHA |
| sigstore/cosign-installer / Cosign | v4.1.4 / v3.1.7 | same file |
| Syft (writes the SBOM) | v1.58.0 `sha256:1be4f32a…` | `.github/workflows/service.yml`, `ci.yml` |
| Kyverno chart / Kyverno | 3.10.0 / 1.20.0, three images by digest | `launchpad-gitops/apps/kyverno.yaml` |
| The healer | Self-Heal's engine, from its `main`, commit `16bbf64` (the image's tag is the commit) | its `charts/runbook-engine/values.yaml` |
| Playwright | 1.66.1 | `e2e/package.json` |
| actions/upload-pages-artifact, deploy-pages | v5.0.1, v5.0.1 | `.github/workflows/demo.yml`, by commit SHA |

Notes
- **Kyverno 1.20.1 is worth the update when it is out:** it can also check which GitHub organisation called the build. The rule has a `shortcut:` comment for it.
- **Traefik 3.8 needs Gateway API 1.7.0.** The `traefik-crds` 1.18.0 chart still ships 1.5.1, so we use the official release file.
- **Traefik 3.8.3, not the chart's default 3.8.2:** 3.8.3 (2026-12-17) fixes security advisories, one rated high (GHSA-jh7r-pf92-7jp8).
