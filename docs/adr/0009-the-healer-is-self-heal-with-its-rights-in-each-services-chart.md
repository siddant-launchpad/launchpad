# 9. The healer is Self-Heal's engine, and its rights come with each service

**Status:** accepted. The engine still runs from a branch.

**The question:** Self-Heal could only repair its own demo. Should Launchpad get a healer of its own, or should that one learn to look after any service? And who gives it permission?

**Decision**
- Self-Heal's engine learned the [healing contract](../healing-contract.md). There is one code base for healing.
- Rights, alert route and settings are part of each service's chart. The healer has no rights of its own in any service's namespace.
- Until the branch is merged into Self-Heal, Launchpad runs that version beside the old one, in the namespace `healing`. The old one looks after the demo only, the new one after everything else.

**Why**
- Two healers would mean two sets of safety rules, and one of them would be the worse one.
- "Off" has to be more than a setting that the healer promises to respect. Without the Role, Kubernetes refuses.
- The healer doesn't have to find out who opted in. A service that hasn't is one it can't even read.
- Beside the old one, a mistake in the new version can't harm Self-Heal's demo.

**The price**
- Two engines run for now, 64 MiB more.
- A right to delete pods can't be limited to some of the pods in a namespace. The healer picks them by label, and Kubernetes doesn't check that.
- An app that Launchpad didn't create needs three objects in its own namespace. An admin has to allow that namespace in the Argo CD project first.
