---
id: INFRA-002
title: Run the CI gates on every pull request and on main
type: infra
epic: INFRA
release: R0
priority: must
size: S
status: todo
depends_on: [INFRA-001]
story:
  as_a: developer
  i_want: typecheck, lint, tests and the card linter to run automatically on every pull request
  so_that: nothing reaches main without the same gates an agent runs locally
nfr: [NFR-COST-01]
pipeline: [PIPE-GATE-01, PIPE-GATE-02, PIPE-GATE-05, PIPE-WFSEC-01, PIPE-WFSEC-05, PIPE-WFSEC-06, PIPE-WFSEC-07, PIPE-COST-01]
external_services: [github-actions]
out_of_scope:
  - Secret and dependency scanning (INFRA-003)
  - Deployment (INFRA-007)
  - Branch protection (INFRA-011)
---

## Context
Pipeline as code in `.github/workflows/`, built to `docs/pipeline-baseline.md`.
It reuses the commands from INFRA-001, one job per gate, so a failing job names
what failed. CI minutes are a budget: runs must be cancelled when superseded and
time-boxed.

## Acceptance criteria

```gherkin
# AC-1
Scenario: A pull request runs every gate
  Given a pull request against main
  When the workflow runs
  Then jobs for typecheck, lint with zero warnings, tests and scripts/lint-cards.py each report a status on the pull request

# AC-2
Scenario: A failing test fails the pipeline
  Given a pull request that breaks one unit test
  When the workflow runs
  Then the tests job fails and the pull request shows a failed check

# AC-3
Scenario: Runs are cancelled when superseded and time-boxed
  Given a pull request receives a new push while its workflow is running
  When the new run starts
  Then the previous run for the same pull request is cancelled
  And every job declares timeout-minutes of 10 or less and the workflow sets top-level permissions with contents read
  And scripts/check-pipeline.py reports no violation for the workflow

# AC-4
Scenario: Dependencies are cached
  Given a second run on an unchanged lockfile
  When the install step runs
  Then the workflow log shows a dependency cache hit

# AC-5
Scenario: A lockfile that only resolves on the developer's platform fails the install
  Given a pull request whose lockfile lists a package that cannot be installed on the CI runner
  When the install job runs with the lockfile frozen
  Then the job fails and names the package
```

## Notes
- Prune if: the project has no code to build or test yet → keep INFRA-001 only; do not prune for any project that merges through pull requests.
- Start from the template's `docs/examples/workflows/ci.yml` (a Node.js example) and adapt the commands; cite the PIPE IDs applied in the workflow header.
- Pin third-party actions to a full commit SHA, or at least an exact major tag (PIPE-WFSEC-05); scheduled and deploy-like workflows never cancel a run in flight (PIPE-WFSEC-07).
- Run lint with zero warnings allowed, so a warning fails the job.
- AC-5 exists because developers often work on a different OS or CPU than the runner and the host: a lockfile written on one platform can silently omit another's optional dependencies.
- Platform-specific packages (a host's SDK, a database vendor's driver) are better caught by a name-prefix check against the allowlist from INFRA-000 than by hand.

## Open questions
