# 6. The cluster checks again, and says no when in doubt

**Status:** accepted

**The question:** the worker already checks each signature. Why check in the cluster too, and what happens when that check is down?

**Decision:** two Kyverno rules, only for service namespaces: `signed-by-launchpad` and `safe-pods`. They look at pods and at Rollouts. If Kyverno doesn't answer, the answer is no.

**Why**
- The worker's check covers only deploys through Launchpad. The cluster's check covers everybody.
- Checking the Rollout stops a bad release before the old version is touched.
- A gate that opens when it breaks isn't a gate.
- Other namespaces never ask Kyverno, so it can't lock out the system or itself. Tested with its pod deleted.

**The price**
- With Kyverno down, a service pod that dies isn't replaced. I run one Kyverno pod to save memory. A real cluster needs three.
- Kyverno 1.20.0 can't check which organisation called the build. Version 1.20.1 can, but on 24 December 2026 it is only a release candidate, and I don't put one in charge of a security gate. Until then the "only its own image" rule covers most of it.
