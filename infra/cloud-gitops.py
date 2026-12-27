#!/usr/bin/env python3
"""Make what the cluster on AWS runs: the branch `aws` of launchpad-gitops. `make cloud-gitops` calls this.

It is `main`, with other addresses, another front door and the newest image. A branch of its own, because the Launchpad on
the laptop writes to `main`: sharing it, each would release, clean up and delete the other one's services. The services,
previews and enrolments on the branch belong to the Launchpad on AWS and are never touched here. Safe to run again: that
is also how a new version of Launchpad gets there.

    infra/cloud-gitops.py <launchpad host> <services host>            shows the change, and asks before it pushes
    infra/cloud-gitops.py <launchpad host> <services host> <folder>   only writes the result to a new folder
"""
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/siddant-launchpad/launchpad-gitops.git"
IMAGE = "siddant-launchpad/launchpad"
COSIGN = re.search(r"FROM (\S+) AS cosign", (ROOT / "backend/Dockerfile").read_text())[1]
OURS = re.compile(r"(launchpad-gitops\.git[^\n]*\n\s+(?:targetRevision|revision): )main\b")   # not Self-Heal's `main`


def run(*command, **more):
    return subprocess.run(command, check=True, text=True, **more)


def swap(text, old, new, times=1):
    if text.count(old) != times:
        sys.exit(f"Expected this {times} times in launchpad-gitops, found it {text.count(old)} times. Update this script:\n{old}")
    return text.replace(old, new)


def convert(here, launchpad, services, commit, digest):
    """Change a checkout of `main` into the one for AWS."""
    for path in (here / "apps").glob("*.yaml"):
        path.write_text(OURS.sub(r"\1aws", path.read_text()))

    path = here / "apps/traefik.yaml"
    text = swap(path.read_text(), '              hostname: "*.localhost"\n', "")
    text = swap(text, "name: laptop-only", "name: cloudfront-only")
    # The node's security group lets only CloudFront in. Other pods stay out, as on the laptop
    text = swap(text, "cidr: 172.18.0.0/16", "cidr: 0.0.0.0/0, except: [10.42.0.0/16]")
    path.write_text(text)

    for name in ("services", "previews"):
        path = here / f"apps/{name}.yaml"
        path.write_text(swap(path.read_text(), "values.yaml\"] }\n", f"values.yaml\"], valuesObject: {{ host: {services} }} }}\n"))

    path = here / "platform/launchpad/backend.yaml"
    text = swap(path.read_text(), "hostnames: [launchpad.localhost]", f"hostnames: [{launchpad}]")
    text, found = re.subn(r"(name: CHART_COMMIT, value: )[0-9a-f]{40}", rf"\g<1>{commit}", text)
    assert found == 1, "CHART_COMMIT"
    addresses = (f"{{ name: PUBLIC_URL, value: \"https://{launchpad}\" }}", f"{{ name: SERVICE_URL, value: \"https://{services}/{{}}\" }}")
    database = '            - { name: DATABASE_URL, value: "postgresql+psycopg://launchpad:$(POSTGRES_PASSWORD)@postgres/launchpad" }\n'
    more = "".join(f"            - {line}\n" for line in (*addresses, "{ name: GITOPS_BRANCH, value: aws }"))
    path.write_text(swap(text, database, database + more, times=2))   # the worker's and the API's

    path = here / "platform/launchpad/kustomization.yaml"
    text, found = re.subn(r"sha256:[0-9a-f]{64}", digest, path.read_text())
    assert found == 1, "digest"
    path.write_text(text)


def newest_image():
    """The commit on GitHub's `main` and its image, which must be signed by Launchpad's own ci.yml for that commit."""
    commit = run("git", "ls-remote", f"https://github.com/{IMAGE}.git", "refs/heads/main", stdout=subprocess.PIPE).stdout.split()[0]
    if "SERVICE_URL" not in run("git", "show", f"{commit}:backend/core/config.py", cwd=ROOT, stdout=subprocess.PIPE).stdout:
        sys.exit("GitHub's `main` doesn't have the AWS changes yet. Push them first.")
    token = json.load(urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{IMAGE}:pull", timeout=20))["token"]
    ask = urllib.request.Request(f"https://ghcr.io/v2/{IMAGE}/manifests/{commit}", method="HEAD", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
                                                      "application/vnd.docker.distribution.manifest.v2+json"})
    try:
        digest = urllib.request.urlopen(ask, timeout=20).headers["docker-content-digest"]
    except urllib.error.HTTPError as exc:
        sys.exit(f"No image for commit {commit[:7]} yet ({exc.code}). Wait until its ci run on GitHub is green.")
    run("docker", "run", "--rm", COSIGN, "verify", f"ghcr.io/{IMAGE}@{digest}", "--certificate-github-workflow-sha", commit,
        "--certificate-identity", f"https://github.com/{IMAGE}/.github/workflows/ci.yml@refs/heads/main",
        "--certificate-oidc-issuer", "https://token.actions.githubusercontent.com", stdout=subprocess.DEVNULL)
    return commit, digest


def main():
    launchpad, services, *folder = sys.argv[1:]
    for host in (launchpad, services):
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]+", host):
            sys.exit(f"Not a host name: {host}")
    with tempfile.TemporaryDirectory() as temporary:
        here = Path(folder[0] if folder else temporary)
        git = lambda *args, **more: run("git", "-C", str(here), *args, **more)  # noqa: E731
        run("git", "clone", "-q", REPO, str(here))
        if git("branch", "-r", "--list", "origin/aws", stdout=subprocess.PIPE).stdout:
            git("checkout", "-q", "aws")
            git("rm", "-rq", "apps", "platform")
            git("checkout", "origin/main", "--", "apps", "platform")
        else:
            git("checkout", "-q", "-b", "aws")
            git("rm", "-rq", "--ignore-unmatch", "services", "previews")   # the laptop's
        convert(here, launchpad, services, *newest_image())
        git("add", "-A")
        if folder:
            return
        if not git("status", "--porcelain", stdout=subprocess.PIPE).stdout:
            sys.exit("Nothing to change: the branch `aws` is up to date.")
        git("--no-pager", "diff", "--cached", "origin/main", "--", "apps", "platform")
        git("--no-pager", "diff", "--cached", "--stat")
        if input("\nPush this to the branch `aws`? A cluster on AWS deploys it within a minute. [y/N] ") != "y":
            sys.exit("Nothing pushed.")
        git("commit", "-qm", "AWS: update from main")
        git("push", "-q", "origin", "aws")


if __name__ == "__main__":
    main()
