# 7. Share Self-Heal's cluster, with Argo Rollouts from the start

**Status:** accepted

**The question:** a separate cluster would keep the two projects apart. Why share one?

**Decision:** Launchpad runs in Self-Heal's kind cluster and uses its Argo CD and monitoring. An Argo CD project keeps Launchpad out of Self-Heal's namespaces. Services are Argo Rollouts, not Deployments.

**Why**
- 16 GB of memory isn't enough for two clusters with two monitoring stacks.
- Self-healing (Phase 6) has to reach the services. Self-Heal can only control Rollouts, so services are Rollouts from day one, and get canary releases with it.

**The price**
- `make stop` stops both projects.
- A shared setting, such as Argo CD's, has to be changed in Self-Heal's repo first.
- Nobody can run Launchpad without Self-Heal.
