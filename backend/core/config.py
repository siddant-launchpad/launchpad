"""Settings, all from the environment. The defaults are the ones used in the cluster."""
import os
from pathlib import Path

ORG = "siddant-launchpad"
GITOPS_REPO = "launchpad-gitops"
GITOPS_BRANCH = os.getenv("GITOPS_BRANCH", "main")   # each cluster has its own, so two Launchpads never undo each other's work
MAIN = "refs/heads/main"
# The only identity allowed to sign images: the shared build workflow
SIGNER = f"https://github.com/{ORG}/launchpad/.github/workflows/service.yml@{MAIN}"

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://launchpad@postgres/launchpad")
MAX_SERVICES = int(os.getenv("MAX_SERVICES", "3"))   # RAM on the laptop is the limit
API_TOKEN = os.getenv("API_TOKEN", "")
MAX_PREVIEWS = int(os.getenv("MAX_PREVIEWS", "2"))   # RAM again
PREVIEW_HOURS = 24

NOTICE = os.getenv("NOTICE", "")   # shown on every page. `make try` says there that it is simulated
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://launchpad.localhost")
SERVICE_URL = os.getenv("SERVICE_URL", "http://{}.localhost")   # {}: the service, or <service>-pr-<number>
WEB = Path(os.getenv("WEB", Path(__file__).parents[2] / "web/dist"))   # the built website
SESSION_DAYS = 7
GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "Iv23liC1dVhtxdPg7oDY")   # public: it is in the sign-in link
GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "")
# GitHub user number -> role, for example "77923058:admin,123:developer". The number survives a rename, and nobody
# can take it over. Everyone else who signs in is a viewer
ROLES = {int(number): role for number, role in (entry.split(":") for entry in os.getenv("ROLES", "").split(",") if entry)}

GITHUB_APP_ID = os.getenv("GITHUB_APP_ID", "6358917")
GITHUB_INSTALLATION_ID = os.getenv("GITHUB_INSTALLATION_ID", "196455227")
GITHUB_KEY_FILE = Path(os.getenv("GITHUB_KEY_FILE", "/secrets/github-app.pem"))

CHART_COMMIT = os.getenv("CHART_COMMIT", "")   # the launchpad commit whose chart new services use
TEMPLATES = Path(os.getenv("TEMPLATES", Path(__file__).parents[2] / "templates"))
SEAL_CERT = os.getenv("SEAL_CERT", "http://sealed-secrets-controller.kube-system:8080/v1/cert.pem")
KUBE_API = os.getenv("KUBE_API", "https://kubernetes.default.svc")
PROMETHEUS = os.getenv("PROMETHEUS", "http://kube-prometheus-stack-prometheus.monitoring:9090")
LOKI = os.getenv("LOKI", "http://loki.logging:3100")
HEALER = os.getenv("HEALER", "http://healer.healing:8080")
# Not offered under "Other apps": the cluster itself and the tools that Launchpad stands on
PLATFORM = {"kube-system", "local-path-storage", "argocd", "argo-rollouts", "monitoring", "logging", "kyverno", "traefik",
            "remediation", "healing", "launchpad"}
# Another healer repairs these already. Two of them would work against each other, so ours may only watch
OTHER_HEALER = {"demo"}
HEALER_TOKEN = os.getenv("HEALER_TOKEN", "")
