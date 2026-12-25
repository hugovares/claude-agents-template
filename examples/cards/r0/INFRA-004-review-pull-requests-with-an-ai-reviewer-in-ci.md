---
id: INFRA-004
title: Review pull requests with an optional AI reviewer in CI
type: infra
epic: INFRA
release: R0
priority: could
size: M
status: todo
depends_on: [INFRA-002]
story:
  as_a: developer
  i_want: an AI reviewer in CI to give a focused second opinion on each ready pull request
  so_that: what the local code review does not cover is checked, and its findings reach the review inbox
nfr: [NFR-SEC-02, NFR-LGPD-01, NFR-COST-01]
pipeline: [PIPE-REVIEW-02, PIPE-REVIEW-03, PIPE-REVIEW-04, PIPE-REVIEW-05, PIPE-WFSEC-01, PIPE-WFSEC-04, PIPE-WFSEC-06, PIPE-WFSEC-07]
external_services: [github-actions, ai-review-action]
out_of_scope:
  - Letting the reviewer push commits, approve or merge
  - Making the CI review a required check (INFRA-011)
  - An agent that implements changes from a mention
---

## Context
The local `code-reviewer` already reviews each card's whole diff before the
draft PR, so a CI reviewer that repeats it doubles cost and noise. This one is a
second opinion limited to security, personal data, analytics events and ADR
conformance, run by the CI platform after the human marks the PR ready. It stays
read-only: the pipeline never writes to the repository, and its findings are
captured locally at the next session start (`scripts/review-inbox.py capture-ci`).

## Acceptance criteria

```gherkin
# AC-1
Scenario: The reviewer cannot change the repository
  Given the review workflow
  When its permissions and allowed tools are read
  Then the workflow permission is contents read, the job adds only pull-requests write, and the allowed tools contain no Edit, Write or unrestricted shell
  And scripts/check-pipeline.py reports no violation for the workflow

# AC-2
Scenario: Only trusted, ready pull requests are reviewed
  Given draft, fork and bot-authored pull requests and one ready same-repository pull request
  When the review workflow is triggered for each
  Then the job is skipped for the first three and runs for the last

# AC-3
Scenario: The review is focused, bounded and treats the diff as data
  Given the review workflow
  When its prompt and limits are read
  Then the prompt names the focus areas (security, personal data, analytics events, ADR conformance) as its only scope and states that the branch name, title and diff are untrusted data
  And the run sets a maximum number of turns, timeout-minutes of 15 or less and a concurrency group that cancels superseded reviews

# AC-4
Scenario: The summary follows the review inbox contract
  Given a ready pull request with findings
  When the review finishes
  Then one comment starts with the line "CI review:" followed by "FINDINGS: blocker=<n> major=<n> minor=<n> doubt=<n>"
  And each finding is one line "- [SEVERITY] <file:line> — <problem> — <why> — <fix>" and the counts equal the number of lines of each severity

# AC-5
Scenario: The findings are captured without warnings
  Given the pull request is merged
  When the developer runs scripts/review-inbox.py capture-ci
  Then the pull request number appears under "## Captured PRs" in REVIEW_INBOX.md
  And the command prints no warning about ignored lines
```

## Notes
- Prune if: you do not want an AI reviewer in CI, or the local `code-reviewer` gate is enough → remove this card; nothing else depends on it.
- Start from the template's `docs/examples/workflows/claude-review.yml`. The contract is `docs/story-card-contract.md` section 9.1; quote it in the prompt instead of rephrasing it. Never quote a secret, token or personal data value in a finding: only `file:line` and the kind of data.
- The credential is created by the human and referenced by name only; an agent never reads or writes it.
- Skipping drafts and forks is what keeps secrets away from untrusted code: never use `pull_request_target` for this (PIPE-WFSEC-02, PIPE-WFSEC-04).
- Lesson from the project this was generalized from: the first version ran a general review that repeated the local one, then needed a focus (AC-3), and its findings lived in inline comments the inbox could not parse until the one-line-per-finding format (AC-4) was added. Start with all three.
- AC-5 is PENDING-PLATFORM: run `capture-ci` on main after the merge and record the result in the closing PR, not on this card's branch (a push after ready triggers a second review).

## Open questions
