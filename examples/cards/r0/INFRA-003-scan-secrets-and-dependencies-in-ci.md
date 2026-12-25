---
id: INFRA-003
title: Scan secrets and vulnerable dependencies in CI
type: infra
epic: INFRA
release: R0
priority: must
size: S
status: todo
depends_on: [INFRA-002]
story:
  as_a: operator
  i_want: leaked secrets and high-severity vulnerable dependencies to fail the pipeline
  so_that: neither an agent nor a human can merge a credential or a known vulnerability by accident
nfr: [NFR-SEC-02]
pipeline: [PIPE-GATE-03, PIPE-GATE-04, PIPE-WFSEC-05, PIPE-MAIN-01]
external_services: [github-actions]
out_of_scope:
  - Paid scanning features of the hosting platform
  - Runtime security headers and a web application firewall (later card)
---

## Context
Free tooling only: a secret scanner job, a dependency audit job and automated
update pull requests. It complements the local layers (the git-guard hook and the
pre-push hook with gitleaks), which protect the developer's machine and not the
repository: a push from another clone or the web editor skips them.

## Acceptance criteria

```gherkin
# AC-1
Scenario: A committed secret fails the pipeline without leaking it into the log
  Given a pull request that adds a file containing a test token in a known secret format
  When the workflow runs
  Then the secret scanning job fails and names the file and line
  And the job log shows the finding redacted, never the token

# AC-2
Scenario: The scanner is pinned, verified and covers the whole history
  Given the secret scanning job
  When its workflow is read
  Then the scanner version is exact and its download is verified against a SHA-256 checksum
  And the checkout fetches the full git history

# AC-3
Scenario: A vulnerable dependency fails the pipeline
  Given a pull request that adds a dependency version with a known high-severity advisory
  When the workflow runs
  Then the dependency audit job fails and names the package and the advisory

# AC-4
Scenario: Updates are proposed automatically for packages and for CI actions
  Given the update bot configuration is on main
  When the repository configuration is read
  Then weekly updates are configured for the app's package manager and for the CI actions
```

## Notes
- Prune if: the project has no third-party dependencies → drop AC-3 and the package half of AC-4; never drop AC-1 and AC-2 for a project whose CI uses secrets (core rule PIPE-GATE-03).
- Start from the secret-scan job of the template's `docs/examples/workflows/ci.yml`. A scanner downloaded unpinned runs in CI with repository access; unredacted output copies the secret into the log.
- Record any allowlisted finding in the scanner config with a reason and an expiry date.
- Actions are dependencies too: their update PRs are the cheapest way to move a pinned SHA forward.

## Open questions
