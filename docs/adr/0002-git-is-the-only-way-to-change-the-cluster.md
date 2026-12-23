# 2. Git is the only way to change the cluster

**Status:** accepted

**The question:** the worker could create a service with a few calls to the Kubernetes API. Why go through a Git commit?

**Decision:** the worker commits to `launchpad-gitops`, and Argo CD applies it. In the cluster the worker can only read. Service repos can't write to the GitOps repo.

**Why**
- One place says what should run, who changed it and when. A rollback is a commit too.
- The worker needs no write access to the cluster. If someone takes it over, they can still commit, but every change is visible in Git and can be reverted.
- If the cluster is lost, the repo describes everything except the data and the key that opens the secrets. I have not tested such a rebuild.

**The price**
- Slower: Argo CD checks Git about once a minute.
- Whoever can write to that repo controls the services, and the rules as well.
- Argo CD's own behaviour becomes my problem. It once retried a refused commit for 24 minutes and ignored the newer one, until I set `retry.refresh`.
