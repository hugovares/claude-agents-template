---
id: INFRA-006
title: Manage repository settings as code
type: infra
epic: INFRA
release: R0
priority: should
size: S
status: todo
depends_on: [INFRA-005]
story:
  as_a: operator
  i_want: the repository's merge settings defined in the IaC project
  so_that: merge hygiene is consistent and a setting cannot drift silently
nfr: [NFR-SEC-02]
pipeline: [PIPE-MAIN-04, PIPE-IAC-03, PIPE-IAC-05, PIPE-WFSEC-04]
external_services: [github]
out_of_scope:
  - Organization-level settings
  - Repository secret values (set by the human, never in IaC state)
  - Branch protection of main (INFRA-011)
---

## Context
Uses the IaC provider for the code host. Everything here works on a free plan;
protection of `main` is a separate, optional card because it may cost money.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Merge hygiene is enforced
  Given the settings are applied by the human
  When the repository settings are read through the code host's API
  Then only squash merge is enabled and head branches are deleted after merge

# AC-2
Scenario: Drift is visible in the CI plan
  Given someone changes a managed setting by hand in the code host's UI
  When the plan job runs with the CI credential
  Then the plan comment reports a change and the job log names the resource and the attribute, without values

# AC-3
Scenario: The CI credential is short-lived and scoped to the plan job
  Given the credential the plan job uses for the code host's provider
  When the workflow and the repository secrets are read
  Then it is the job's own token, valid only while the job runs
  And the plan job is the only job granted a write scope and runs only after the pull request is marked ready, never for forks
  And no long-lived token for this purpose exists among the repository secrets

# AC-4
Scenario: The CI plan reports no change on unchanged settings
  Given the settings match the code
  When the plan job runs on a pull request that touches infra/
  Then the plan comment reports "No changes"
  And values that another integration writes into the repository (for example a homepage URL) are declared in the code, not ignored
```

## Notes
- Prune if: repository settings are managed by hand and drift does not matter, or the organization sets them by policy → remove this card (INFRA-011 then manages its own ruleset, or is pruned too).
- Some providers return the merge settings only to a credential with write scope, so a read-only token produces a false drift (see INFRA-005 AC-5). Prove AC-2 and AC-4 with the CI credential, never the developer's local one. If the job's own token still does not return the settings, stop and report: a long-lived token is a human decision recorded in CONTEXT.md section 6 (PIPE-IAC-03).
- A write scope widens the blast radius of a compromised step: that is why it lives in one job behind the draft and fork gate, with a comment saying why (PIPE-WFSEC-01).
- Deleting a now-unused long-lived secret is a human step; do it after AC-4 is proven.

## Open questions
