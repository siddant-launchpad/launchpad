# 5. One shared build, signed without a key

**Status:** accepted

**The question:** how does the cluster know that an image was tested and scanned?

**Decision:** one reusable workflow in the `launchpad` repo builds every service. It scans first and signs last, with Cosign's keyless signing. The certificate names that workflow, so its signature means "it went through these steps".

**Why**
- A service's repo only calls the workflow, so it can't quietly drop the scan.
- There is no private key to store, leak or rotate.
- The cluster has to trust one identity, not one per service.

**The price**
- A mistake in that one workflow affects every service.
- Every signature is a permanent public record. That is fine here, because the repos are public.
- It needs GitHub and Sigstore to be reachable.
- The workflow is public, so a stranger can call it and get the same identity. That is why the calling repo is checked too: by the worker before a deploy, and in the cluster by allowing each namespace only its own image. Only that service's repo publishes there.
