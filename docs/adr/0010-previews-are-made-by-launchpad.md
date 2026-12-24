# 10. Launchpad makes the previews, not Argo CD's pull request generator

**Status:** accepted

**The question:** Argo CD has a generator that creates one Application per open pull request. My brief names it. Why did I build this part myself?

**Decision:** Launchpad's worker looks at the open pull requests of each service. For each one it writes a folder `previews/<service>-pr-<number>` into `launchpad-gitops`, and removes it again. An ordinary ApplicationSet turns every folder into an Application, with a namespace of its own.

**Why**
- **The image is checked first.** The worker waits for the build, verifies the signature and writes the digest. The generator only knows the commit, so it would deploy a tag before the image exists.
- **There are limits.** At most two copies at once, and 24 hours each, because my laptop has 16 GB. The generator has neither.
- **Git stays the only way into the cluster.** Every preview, and its end, is a commit. With the generator, the list of pull requests on GitHub would decide.
- **No new secret.** The generator needs a GitHub token inside Argo CD, or it gets 60 requests an hour. The worker already has its own.

**The price**
- About 170 lines of code to test and look after. The generator is one block of YAML, and on a real cluster with autoscaling I would try it first.
- Only services made by Launchpad get previews.
- It is slower by up to one round of Argo CD, one to two minutes.
