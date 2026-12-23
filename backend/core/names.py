"""Which service names are allowed. A name becomes a repo, a namespace, a web address and a Kubernetes Service."""
import re

PATTERN = re.compile(r"[a-z][a-z0-9-]{1,28}[a-z0-9]")   # the same rule as templates/render.sh
RESERVED = {
    "launchpad", "launchpad-gitops", "launchpad-check", "python-base",   # existing repos, images and the website's address
    "postgres", "valkey",                                 # names the chart uses inside every service's namespace
    "api", "admin", "app", "auth", "web", "www", "localhost", "grafana", "prometheus", "argocd", "traefik",
}


def problem(name: str) -> str | None:
    if not PATTERN.fullmatch(name):
        return "Use 3 to 30 characters: a-z, 0-9 and -. Start with a letter and don't end with -."
    if "--" in name:
        return "Don't use two dashes in a row."
    if re.search(r"-pr-\d+$", name):   # orders-pr-7.localhost is the preview of pull request 7 of orders
        return "Names that end like -pr-7 are for previews. Choose another name."
    if name in RESERVED:
        return f"'{name}' is reserved. Choose another name."
    return None
