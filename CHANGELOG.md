# Changelog

The newest first. Dates are from the Git history.

## Unreleased

**New**
- The demo starts with a page that says what Launchpad is, and a tour of four steps: create, launch, an unsigned image refused, a service healed.
- `make try`: the website, API, worker and database with only Docker. GitHub and the cluster are simulated.
- Shared links to the demo show a title, a text and a picture.
- CONTRIBUTING, issue templates and this changelog.

**Better**
- A long list of incidents shows the newest 12 first.
- A shorter README. All results are in [docs/results.md](docs/results.md), the API examples in [docs/api.md](docs/api.md).

**Fixed in the demo**
- The replayed launch says on its own page that it is a replay, and of which service.
- After it, and in Activity, links no longer lead to pages that were never recorded.
- The website no longer shows "Sign in" for a moment while it loads.

## 27 December 2026

- AWS: the addresses, the GitOps branch and the Terraform code are ready and tested offline. Nothing is deployed there.
- Fixed: one worker job in trouble no longer holds up the others.
- Fixed: a job that can't be read no longer ends a service made from the worker template.
- Fixed: a null byte in a name or an address is refused properly instead of causing an error 500.
- Fixed: a Rollout with a `workloadRef` no longer stops the search for other apps.

## 26 December 2026

- MIT license, and a video.

## 23 to 25 December 2026

The platform itself, built in this order: the templates and the shared signed build, the create-service engine, the website, the cluster's signature rules, monitoring and rollback, healing, previews of pull requests, and the public demo.
