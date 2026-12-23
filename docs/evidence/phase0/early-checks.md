# Early checks (CLAUDE.md section 5)

2026-12-23. "Docs" means read in the official documentation. "Live" means seen working on our own setup.

| # | Question | Docs | Live |
|---|---|---|---|
| 1 | Can the GitHub App create repos and commit workflow files with few permissions? | Yes | **Yes.** The App created a repo and committed a workflow file. Writing to `launchpad` was refused (403) |
| 2 | Are new GHCR packages public? | No, private by default | **Yes, if the organisation allows Public packages.** The first image was private; a second one, published after checking that setting, was public at once |
| 3 | Which identity does Cosign record for a reusable workflow? | The reusable workflow's | **The reusable workflow's.** The wrong identity and the wrong calling repo were both refused |
| 4 | Does GitHub login work with our localhost address? | Must match exactly | **Yes.** GitHub returned to `http://launchpad.localhost/api/auth/callback` with a code |
| 5 | Does `*.localhost` resolve? | - | Yes: `curl`, the system resolver and the browser (Chromium-based) |

**1. Permissions.** Creating repos needs only "Repository creation" (write), not the much wider "Administration". Pushing code needs "Contents" (write), and files in `.github/workflows` also need "Workflows" (write). The App automatically gets access to repos it creates.
**Correction from Phase 2:** the access to a new repo only comes if it is made with a token that has all of the App's rights. With a trimmed token the repo exists, but the App can't open it.
Open point for Phase 2 (decided: the App has it, used only in short-lived tokens for one repo): archiving a repo, or deleting one during an undo, needs "Administration". Decide then.

**2. GHCR.** The docs say a first publish is private. In practice an image published by a workflow in a public repo starts public when Organisation settings > Packages > Package creation allows Public. So the cluster and Kyverno need no pull credential. An image that started private stays private until someone changes it by hand. The template check in Phase 1 must confirm that a new image is public.

**3. Signing identity.** Fulcio uses `job_workflow_ref`, so the certificate should say
`https://github.com/siddant-launchpad/launchpad/.github/workflows/<file>.yml@refs/heads/main`, issuer `https://token.actions.githubusercontent.com`.
**Risk found:** our reusable workflow is public, so a stranger can call it from their own repo and get the same identity. The Kyverno policy must also check the calling repository's owner, which is a separate field in the certificate.

**Live result for 3:** the certificate says `https://github.com/siddant-launchpad/launchpad/.github/workflows/signing-check.yml@refs/heads/main`, and its workflow repository field says `siddant-launchpad/launchpad-check`. Kyverno must check both. Cosign 3 stores the signature in its newer bundle format, so check in Phase 4 that Kyverno can read it. Every signature is a permanent public record.

**4. Callback.** GitHub now compares callback URLs exactly unless wildcard matching is on. Use `http://launchpad.localhost/api/auth/callback` and leave wildcards off.

**5. Names.** `getent` returns `::1` and `curl` falls back to `127.0.0.1`, which is where kind listens.

Sources: github/docs (`choosing-permissions-for-a-github-app`, `configuring-a-packages-access-control-and-visibility`, `about-the-user-authorization-callback-url`), sigstore/fulcio `docs/oidc.md`, Traefik 3.8 Gateway API provider docs.
