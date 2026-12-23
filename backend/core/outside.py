"""Everything else Launchpad talks to: the image registry, Cosign, kubeseal and the cluster (read only)."""
import base64
import json
import ssl
import subprocess
from pathlib import Path

import httpx

from core import config
from core.errors import Permanent

ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
MANIFESTS = "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, " \
            "application/vnd.docker.distribution.manifest.v2+json"


def image_digest(name, tag):
    """The digest behind a tag. None: no such image, or it isn't public."""
    repo = f"{config.ORG}/{name}"
    with httpx.Client(base_url="https://ghcr.io", timeout=20) as http:
        token = http.get("/token", params={"scope": f"repository:{repo}:pull"}).json().get("token")
        if not token:
            return None
        r = http.head(f"/v2/{repo}/manifests/{tag}", headers={"Authorization": f"Bearer {token}", "Accept": MANIFESTS})
    if r.status_code in (401, 403, 404):
        return None
    r.raise_for_status()
    return r.headers["docker-content-digest"]


def image_exists(name):
    """True if anything was ever published under this name."""
    r = httpx.get("https://ghcr.io/token", params={"scope": f"repository:{config.ORG}/{name}:pull"}, timeout=20)
    if r.status_code not in (200, 401, 403):
        r.raise_for_status()
    return r.status_code == 200


def cosign(command, name, digest, *more, ref=config.MAIN):
    """Accepts only what the shared workflow signed, called by this service's repo, on main (or for a pull request)."""
    return subprocess.run(
        ["cosign", command, f"ghcr.io/{config.ORG}/{name}@{digest}",
         "--certificate-identity", config.SIGNER,
         "--certificate-oidc-issuer", "https://token.actions.githubusercontent.com",
         "--certificate-github-workflow-repository", f"{config.ORG}/{name}",
         "--certificate-github-workflow-ref", ref, *more],
        capture_output=True, text=True, timeout=90)


def verify_signature(name, digest, commit, ref=config.MAIN):
    """Signed by our pipeline, for exactly this commit. No commit: a service from before Launchpad, whose commit isn't known."""
    done = cosign("verify", name, digest, *(["--certificate-github-workflow-sha", commit] if commit else []), ref=ref)
    if done.returncode == 0:
        return
    if "no matching" in done.stderr or "no signatures" in done.stderr:
        raise Permanent(f"The image's signature was refused: {done.stderr.strip()[-300:]}")
    raise RuntimeError(f"cosign: {done.stderr.strip()[-300:]}")


def sbom_packages(name, digest):
    """How many packages the image's signed SBOM lists. None: it has no SBOM from our pipeline."""
    done = cosign("verify-attestation", name, digest, "--type", "cyclonedx")
    if done.returncode == 0:
        statement = json.loads(base64.b64decode(json.loads(done.stdout.splitlines()[0])["payload"]))
        return sum(part["type"] == "library" for part in statement["predicate"]["components"])
    if "no matching attestations" in done.stderr or "none of the attestations matched" in done.stderr:
        return None
    raise RuntimeError(f"cosign: {done.stderr.strip()[-300:]}")


def seal(name, values, namespace=None):
    """A SealedSecret: only the cluster can open it, and only in this service's namespace."""
    secret = {"apiVersion": "v1", "kind": "Secret", "stringData": values,
              "metadata": {"name": f"{name}-secrets", "namespace": namespace or f"svc-{name}"}}
    done = subprocess.run(["kubeseal", "--cert", config.SEAL_CERT, "-o", "yaml"], input=json.dumps(secret),
                          capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise RuntimeError(f"kubeseal: {done.stderr.strip()[-300:]}")
    return done.stdout


def cluster(path):
    """Read one object from the Kubernetes API. None if it doesn't exist."""
    inside = ACCOUNT.exists()
    headers = {"Authorization": f"Bearer {(ACCOUNT / 'token').read_text()}"} if inside else {}
    r = httpx.get(config.KUBE_API + path, headers=headers, timeout=20,
                  verify=ssl.create_default_context(cafile=ACCOUNT / "ca.crt") if inside else True)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()
