#!/usr/bin/env python3
"""Ask the real cluster to run good and bad pods in the namespace of `orders`: infra/check-policies.py

Every request is a server-side dry run: it passes the same gatekeeper as a real one, but nothing is ever created.
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

KUBECTL = ["kubectl", "--context", "kind-self-heal"]
# Published into the service's own place in the registry by a workflow of its own, around Launchpad's pipeline
# (github.com/siddant-launchpad/orders/actions/runs/51411435195). Only the signature gives them away.
ORDERS = "ghcr.io/siddant-launchpad/orders@sha256:"
UNSIGNED = ORDERS + "6a574d4124812a578b79cefe3e0cba76a430b7a0fadb746a94f7b509d4a8a797"
SIGNED_ELSEWHERE = ORDERS + "52f779cf53b67fe2e553ad3a73b44ca83bb0e6f25d79b42a898577d40d6f23ff"
STRANGER = "cgr.dev/chainguard/static@sha256:9616212efb30553fb3426d2ce6dc82ff0c0199b209052683a76401331b654b80"   # signed by Chainguard

SIGNED, OWN, ROOT, LIMITS, RIGHTS = "not signed by", "only run its own image", "run as root", "CPU limit", "privileged"


def live_image(service):
    return subprocess.run([*KUBECTL, "-n", f"svc-{service}", "get", "rollout", service, "-o",
                           "jsonpath={.spec.template.spec.containers[0].image}"], check=True, capture_output=True, text=True).stdout


def cases(image, other):
    """Name, the words the refusal must contain (None: must be allowed), and the pod."""
    def pod(container=None, **spec):
        c = {"name": "c", "image": image, "resources": {"limits": {"cpu": "100m", "memory": "64Mi"}},
             "securityContext": {"allowPrivilegeEscalation": False}} | (container or {})
        return {"securityContext": {"runAsNonRoot": True, "runAsUser": 10001}, "containers": [c]} | spec
    hidden = pod({"image": UNSIGNED})["containers"][0] | {"name": "hidden"}
    yield "the service's own image", None, pod()
    yield "an unsigned image", SIGNED, pod({"image": UNSIGNED})
    yield "an image signed by another workflow", SIGNED, pod({"image": SIGNED_ELSEWHERE})
    yield "an image signed by another company", OWN, pod({"image": STRANGER})
    yield "an unsigned image in an init container", "is not verified", pod(initContainers=[hidden])
    yield "another service's image, properly signed", OWN, pod({"image": other})
    yield "a tag instead of a digest", "digest", pod({"image": image.split("@")[0] + ":latest"})
    yield "a privileged pod", RIGHTS, pod({"securityContext": {"privileged": True}})
    yield "a pod that may gain rights", RIGHTS, pod({"securityContext": {}})
    yield "an added capability", RIGHTS, pod({"securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"add": ["SYS_ADMIN"]}}})
    yield "the node's network", RIGHTS, pod(hostNetwork=True)
    yield "the node's disk", RIGHTS, pod(volumes=[{"name": "disk", "hostPath": {"path": "/"}}])
    yield "root", ROOT, pod({"securityContext": {"allowPrivilegeEscalation": False, "runAsUser": 0}})
    yield "no word about root", ROOT, pod(securityContext={})
    yield "no limits", LIMITS, pod({"resources": {}})
    yield "no memory limit", LIMITS, pod({"resources": {"limits": {"cpu": "100m"}}})


def ask(n, case):
    name, expected, spec = case
    pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": f"check-{n}", "namespace": "svc-orders"}, "spec": spec}
    done = subprocess.run([*KUBECTL, "create", "--dry-run=server", "-f", "-"], input=json.dumps(pod), capture_output=True, text=True)
    refused = "denied the request" in done.stderr
    ok = done.returncode == 0 if expected is None else refused and expected in done.stderr
    return ok, name, "allowed" if done.returncode == 0 else done.stderr.strip()


def main():
    with ThreadPoolExecutor(4) as pool:   # a few at a time, or the checks slow each other down
        results = list(pool.map(lambda c: ask(*c), enumerate(cases(live_image("orders"), live_image("emails")))))
    for ok, name, answer in results:
        print(f"{'ok  ' if ok else 'BAD '} {name}\n       {answer}\n")
    bad = sum(not ok for ok, *_ in results)
    print(f"{len(results) - bad} of {len(results)} as expected")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
