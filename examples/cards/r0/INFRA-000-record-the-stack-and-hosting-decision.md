---
id: INFRA-000
title: Record the stack and hosting decision as an ADR
type: spike
epic: INFRA
release: R0
priority: must
size: S
status: todo
depends_on: []
story:
  as_a: developer
  i_want: the stack, hosting, CI platform, repository visibility and IaC tooling decided and written down
  so_that: every later card builds on one approved decision instead of agents choosing on their own
nfr: [NFR-COST-01, NFR-SEC-02]
pipeline: [PIPE-COST-02, PIPE-MAIN-03]
out_of_scope:
  - Creating any cloud resource (INFRA-005 onwards)
  - Choosing providers for product features such as payments or shipping
---

## Context
Every later R0 card is written against "the stack approved in ADR 0001", so this
card comes first. The agent researches the current plan limits of each candidate
and drafts the ADR; the human decides and approves it. Prices and free-plan limits
change often: cite the pages read during the spike, never memory.

## Acceptance criteria

```gherkin
# AC-1
Scenario: The ADR records the decision with its alternatives
  Given the repository has no docs/adr/ directory
  When the spike is finished
  Then docs/adr/0001-stack-and-hosting.md exists with the sections Context, Decision, Alternatives considered, Consequences and Costs
  And the Alternatives section compares the chosen stack with at least one other

# AC-2
Scenario: Costs and limits are explicit per service and per phase
  Given the ADR Costs section
  When it is read
  Then each service lists its plan, its monthly price for the proof of concept and for go-live, and the source URL with the date it was checked
  And the free-plan limits the project depends on (CI minutes, error events, database branches, retention) are listed, and services whose plan forbids commercial use are flagged for the go-live decision

# AC-3
Scenario: Decisions that block other cards are recorded
  Given the ADR Decision section
  When it is read
  Then it states the CI platform, the repository visibility, the IaC tool and its state backend, the hosting and database regions and the staging domain
  And CONTEXT.md sections 2 and 6 hold the same values, including whether server-side branch protection is adopted or deliberately skipped

# AC-4
Scenario: Human approval is recorded before infrastructure work starts
  Given the ADR is written
  When the human approves it
  Then the ADR status line reads "Accepted" with the approval date
  And scripts/cards-status.py lists INFRA-001 as ready to start

# AC-5
Scenario: The portability rule is recorded
  Given the ADR Consequences section
  When it is read
  Then it states that any hosting-specific API of the chosen platform needs its own ADR before use
  And CONTEXT.md section 3 repeats the rule, and an allowlist file under docs/adr/ exists, empty or listing approved packages with their ADR number
```

## Notes
- Prune if: an accepted ADR for the stack already exists → set this card to `done` instead of deleting it, so the `depends_on` of the other R0 cards keeps resolving. Deleting any R0 card means removing its ID from the `depends_on` of the cards that list it.
- Free-plan limits and who pays are decisions, not defaults: a limit nobody wrote down is found when it is hit (PIPE-COST-02).
- Present the repository-visibility trade-off: private repositories may need a paid plan for server-side branch protection (PIPE-MAIN-03, INFRA-011).
- The ADR also fixes where `docs/pipeline-baseline.md` deviations are recorded: CONTEXT.md section 6.

## Open questions
- [ ] Which stack, hosting platform, database and CI platform? (blocking)
- [ ] Which budget, repository visibility and staging domain? (blocking)
