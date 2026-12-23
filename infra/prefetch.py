#!/usr/bin/env python3
"""Put an image in the cluster before a deploy needs it: infra/prefetch.py siddant-launchpad/launchpad@sha256:...

On a slow connection one download from GitHub's registry stalls, and the cluster uses one per layer. This takes only the
layers the cluster doesn't have, in many small pieces, and checks every layer against its digest. It deploys nothing.
"""
import hashlib
import json
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException

NODE = "self-heal-control-plane"
PIECE = 1_000_000
CTR = ["docker", "exec", "-i", NODE, "ctr", "-n", "k8s.io"]
TYPES = ("application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
         "application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json")


def get(url, token=None, **headers):
    ask = urllib.request.Request(url, headers=headers)
    if token:
        ask.add_unredirected_header("Authorization", f"Bearer {token}")   # the registry redirects to another host
    with urllib.request.urlopen(ask, timeout=20) as answer:
        return answer.status, answer.read()


def again(what, tries=30):
    for n in range(tries):
        try:
            return what()
        except (OSError, HTTPException) as exc:   # a stall, a reset, an HTTP error or half an answer
            if n == tries - 1:
                raise
            print(f"  again: {exc}", flush=True)
            time.sleep(min(n + 1, 5))


def main(image):
    repo, digest = image.removeprefix("ghcr.io/").split("@")

    def token():
        return json.loads(get(f"https://ghcr.io/token?scope=repository:{repo}:pull")[1])["token"]

    def manifest(which):
        body = again(lambda: get(f"https://ghcr.io/v2/{repo}/manifests/{which}", token(), Accept=TYPES)[1])
        assert "sha256:" + hashlib.sha256(body).hexdigest() == which, "the registry sent another manifest"
        return json.loads(body)

    def blob(thing):
        def piece(start):
            end = min(start + PIECE, thing["size"]) - 1
            status, body = get(f"https://ghcr.io/v2/{repo}/blobs/{thing['digest']}", token(), Range=f"bytes={start}-{end}")
            if len(body) != end - start + 1:
                raise OSError(f"HTTP {status}, {len(body)} bytes for a piece of {end - start + 1}")
            return body

        with ThreadPoolExecutor(16) as pool:
            body = b"".join(pool.map(lambda start: again(lambda: piece(start)), range(0, thing["size"], PIECE)))
        assert "sha256:" + hashlib.sha256(body).hexdigest() == thing["digest"], "a layer doesn't match its digest"
        return body

    found = manifest(digest)
    if "manifests" in found:
        found = manifest(next(m["digest"] for m in found["manifests"] if m["platform"]["architecture"] == "amd64"))
    # The cluster drops a layer's download once it is unpacked, and knows it by the chain of all layers up to it
    config = json.loads(blob(found["config"]))
    here = subprocess.run([*CTR, "snapshots", "ls"], check=True, capture_output=True, text=True).stdout.split()
    chain, missing = "", []
    for layer, diff in zip(found["layers"], config["rootfs"]["diff_ids"], strict=True):
        chain = "sha256:" + hashlib.sha256(f"{chain} {diff}".encode()).hexdigest() if chain else diff
        if chain not in here:
            missing.append(layer)
    size = sum(layer["size"] for layer in missing) / 1e6
    print(f"{len(missing)} of {len(found['layers'])} layers to download, {size:.2f} MB", flush=True)

    for layer in missing:
        started = time.time()
        subprocess.run([*CTR, "content", "ingest", "--expected-digest", layer["digest"], "--expected-size", str(layer["size"]),
                        f"prefetch-{layer['digest'][7:19]}"], input=blob(layer), check=True)
        print(f"  {layer['digest'][7:19]} {layer['size'] / 1e6:.2f} MB in {time.time() - started:.0f} s", flush=True)
    subprocess.run(["docker", "exec", NODE, "crictl", "pull", f"ghcr.io/{repo}@{digest}"], check=True, timeout=300)


if __name__ == "__main__":
    main(sys.argv[1])
