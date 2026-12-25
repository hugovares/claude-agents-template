---
id: INFRA-005
title: Set up the IaC foundation with a plan on every infrastructure pull request
type: infra
epic: INFRA
release: R0
priority: must
size: M
status: todo
depends_on: [INFRA-000, INFRA-002]
story:
  as_a: operator
  i_want: all infrastructure defined as code with remote state and a plan on every pull request that touches it
  so_that: every infrastructure change is reviewable as a diff and nothing is created by hand
nfr: [NFR-SEC-02, NFR-COST-01]
pipeline: [PIPE-IAC-01, PIPE-IAC-02, PIPE-IAC-03, PIPE-IAC-04, PIPE-IAC-05, PIPE-IAC-06, PIPE-WFSEC-03, PIPE-WFSEC-04]
external_services: [iac-state-backend]
out_of_scope:
  - Application resources (INFRA-006, INFRA-007)
  - Any apply or destroy run by an agent or by CI
---

## Context
`infra/` holds the root module with the tool and provider versions pinned and the
state backend chosen in ADR 0001. CI runs format check, validate and plan on pull
requests that touch `infra/`. Apply is human-only, run from the developer's own
terminal after reading the plan (`CLAUDE.md` section 1): agents and CI propose, the
human changes real resources.

## Acceptance criteria

```gherkin
# AC-1
Scenario: The code is formatted, valid and pinned
  Given the infra/ directory
  When the format check and validate run in CI in a job that has no secrets
  Then both exit with code 0
  And the IaC tool version and every provider version are pinned and the lock file is committed

# AC-2
Scenario: A pull request that touches infra gets a plan without values
  Given a ready pull request from the same repository that changes a file under infra/
  When the workflow runs
  Then the plan job posts a comment with a one-line summary (to add, to change, to destroy) and the names of the changed resources and attributes
  And the comment and the job log contain no attribute value
  And pull requests that do not touch infra/, drafts and forks skip the plan job

# AC-3
Scenario: State is remote and no state or variable file is tracked
  Given a fresh clone with valid backend credentials
  When the IaC tool initializes
  Then the state is read from the remote backend
  And git tracks no state file and no variable file, and .gitignore excludes the plugin cache, state files and variable files

# AC-4
Scenario: CI cannot apply
  Given every workflow file in .github/workflows/
  When they are searched for the IaC tool's apply and destroy commands
  Then no match is found
  And a test fails if a later change adds one

# AC-5
Scenario: The CI plan reports no change when nothing changed
  Given infra/ matches the real resources
  When the plan job runs on a pull request with the credential the CI uses
  Then the plan comment reports "No changes"
  And the proof was run with the CI credential, not the developer's local one
```

## Notes
- Prune if: the project defines no infrastructure as code (the hosting is configured only through the platform) → remove this card, then drop it from the `depends_on` of INFRA-006, INFRA-007 and INFRA-011 and delete INFRA-006.
- Start from the template's `docs/examples/workflows/terraform.yml` (validate and plan only) and cite the PIPE IDs applied. The plan prints attribute values, some of which are secret in state: only the summary and the names leave the runner (PIPE-IAC-01).
- AC-5 is the lesson of a false drift: a read-only CI credential made the provider API answer with fewer fields than the developer's full one, so every plan proposed to set values again, and the proof had been run only with the local credential. Fix such a plan at its cause (a short-lived credential with the scope the provider needs, in the plan job only, behind the draft and fork gate); never silence it with `ignore_changes` for something the code manages (PIPE-IAC-05).
- Never pipe a plan into a command that can close early (for example `head`): killing it mid-run leaves the state locked, and unlocking is human-only.
- The human applies; an agent that finds the plan needs an apply says so and stops.

## Open questions
