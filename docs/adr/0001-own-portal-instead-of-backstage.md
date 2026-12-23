# 1. Our own portal instead of Backstage

**Status:** accepted. Facts about Backstage read in its documentation on 24 December 2026 (version 1.58).

**The question:** [Backstage](https://backstage.io) is the best-known open-source developer portal. Why build one?

**Decision:** build a small portal: FastAPI, Postgres and React.

**Why**
- **Memory.** Backstage's guide asks for at least 6 GB for a standalone app. My laptop has 16 GB, and the cluster with Self-Heal already uses more than 4 GB.
- **Backstage would not have replaced the hard part.** The platform is the pipeline, the signatures, the GitOps flow, and a create that survives a crash or cleans up after itself. With Backstage I would still write that, as plugins and template actions.
- **I can explain every line.** That is the point of a portfolio project.

**What Backstage does better**
- **A real software catalog.** It holds services, websites, libraries and data pipelines, with their owners, read from files in each repo. Launchpad knows only what it made itself.
- **Documentation next to the code** (TechDocs). Launchpad has nothing like it.
- **A large plugin ecosystem.** Launchpad has what I wrote.
- **A community and a future.** It is a CNCF Incubating project. Launchpad has one maintainer.
- **Changing a template is easier for others:** forms and steps are written in YAML.

**Closer than people think:** Backstage's templates can also create a repo and register the service. Since 1.55, a crashed template run can continue from its last finished step, if you turn that on. It is off by default. In the pages I read, I found no automatic clean-up of what a failed run had already created. Launchpad does that.

**When I would choose Backstage:** in a company with many teams and hundreds of services, where finding things and their owners is the main problem. I would keep Launchpad's engine and call it from a Backstage template.

**The price:** I maintain all of it: sign-in, roles, accessibility and design.

Sources: [getting started](https://backstage.io/docs/getting-started/), [overview](https://backstage.io/docs/overview/what-is-backstage), [catalog](https://backstage.io/docs/features/software-catalog/), [templates](https://backstage.io/docs/features/software-templates/), [1.55 changelog](https://backstage.io/docs/releases/v1.55.0-next.0-changelog).
