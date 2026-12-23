# 8. A rollback is a commit, and it skips the canary

**Status:** accepted

**The question:** Argo Rollouts can go back by itself with `undo`, in seconds. Why does Roll back make a commit, and why doesn't the old version get a canary like every other release?

**Decision:** Launchpad commits the earlier image digest to `launchpad-gitops` and follows it until the service is healthy. The chart sets `rollbackWindow: { revisions: 3 }`, so Argo Rollouts switches to one of the last three versions at once. Only a version that was healthy before can be chosen, and its signature is checked again.

**Why**
- With `undo`, Git would still name the bad version. Argo CD would bring it back at the next sync.
- The history shows who rolled back, when, and to what.
- The two-minute canary protects against an unknown version. A rollback goes to a known one, while users see errors.

**The price**
- Slower than `undo`: 95 s in the first measured run. About 3 s of that is the change in the cluster, most of the rest is waiting for Argo CD to look at Git.
- A version that was healthy a week ago may not fit today's database. The page says so when the service has one, but nothing checks it.
- An older version than the last three still gets the canary.
