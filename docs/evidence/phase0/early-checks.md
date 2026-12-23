# Early checks (CLAUDE.md section 5)

2026-12-23. "Docs" means read in the official documentation. "Live" means seen working on our own setup.

| # | Question | Docs | Live |
|---|---|---|---|
| 1 | Can the GitHub App create repos and commit workflow files with few permissions? | Yes | Partly: the App has the permissions and reaches only `launchpad-gitops`. Creating a repo: **not yet** |
| 2 | Are new GHCR packages public? | No, private by default | **Not yet**, needs a first image |
| 3 | Which identity does Cosign record for a reusable workflow? | The reusable workflow's | **Not yet**, needs a first signature |
| 4 | Does GitHub login work with our localhost address? | Must match exactly | **Not yet**, needs a login attempt |
| 5 | Does `*.localhost` resolve? | - | Yes: `curl`, the system resolver and the browser (Chromium-based) |

**1. Permissions.** Creating repos needs only "Repository creation" (write), not the much wider "Administration". Pushing code needs "Contents" (write), and files in `.github/workflows` also need "Workflows" (write). The App automatically gets access to repos it creates.
Open point for Phase 2: archiving a repo, or deleting one during an undo, needs "Administration". Decide then.

**2. GHCR.** The docs say a first publish is private. In Self-Heal one package linked to a public repo was public straight away, so test it. Making a package public is a web page action, and it can't be reversed. If ours start private, the cluster and Kyverno need a read-only pull secret.

**3. Signing identity.** Fulcio uses `job_workflow_ref`, so the certificate should say
`https://github.com/siddant-launchpad/launchpad/.github/workflows/<file>.yml@refs/heads/main`, issuer `https://token.actions.githubusercontent.com`.
**Risk found:** our reusable workflow is public, so a stranger can call it from their own repo and get the same identity. The Kyverno policy must also check the calling repository's owner, which is a separate field in the certificate.

**4. Callback.** GitHub now compares callback URLs exactly unless wildcard matching is on. Use `http://launchpad.localhost/api/auth/callback` and leave wildcards off.

**5. Names.** `getent` returns `::1` and `curl` falls back to `127.0.0.1`, which is where kind listens.

Sources: github/docs (`choosing-permissions-for-a-github-app`, `configuring-a-packages-access-control-and-visibility`, `about-the-user-authorization-callback-url`), sigstore/fulcio `docs/oidc.md`, Traefik 3.8 Gateway API provider docs.
