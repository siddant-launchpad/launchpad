"""Settings, all from the environment. The defaults are the ones used in the cluster."""
import os
from pathlib import Path

ORG = "siddant-launchpad"
GITOPS_REPO = "launchpad-gitops"
MAIN = "refs/heads/main"
# The only identity allowed to sign images: the shared build workflow
SIGNER = f"https://github.com/{ORG}/launchpad/.github/workflows/service.yml@{MAIN}"

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://launchpad@postgres/launchpad")
MAX_SERVICES = int(os.getenv("MAX_SERVICES", "3"))   # RAM on the laptop is the limit
API_TOKEN = os.getenv("API_TOKEN", "")

GITHUB_APP_ID = os.getenv("GITHUB_APP_ID", "6358917")
GITHUB_INSTALLATION_ID = os.getenv("GITHUB_INSTALLATION_ID", "196455227")
GITHUB_KEY_FILE = Path(os.getenv("GITHUB_KEY_FILE", "/secrets/github-app.pem"))

CHART_COMMIT = os.getenv("CHART_COMMIT", "")   # the launchpad commit whose chart new services use
TEMPLATES = Path(os.getenv("TEMPLATES", Path(__file__).parents[2] / "templates"))
SEAL_CERT = os.getenv("SEAL_CERT", "http://sealed-secrets-controller.kube-system:8080/v1/cert.pem")
KUBE_API = os.getenv("KUBE_API", "https://kubernetes.default.svc")
