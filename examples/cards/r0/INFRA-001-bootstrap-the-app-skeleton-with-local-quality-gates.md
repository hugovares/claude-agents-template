---
id: INFRA-001
title: Bootstrap the app skeleton with local quality gates
type: chore
epic: INFRA
release: R0
priority: must
size: M
status: todo
depends_on: [INFRA-000]
story:
  as_a: developer
  i_want: a minimal app with typecheck, lint and tests runnable with one command each
  so_that: every agent can verify its own work before any card reaches review
nfr: [NFR-OBS-01]
pipeline: [PIPE-GATE-01]
out_of_scope:
  - Any product feature
  - CI (INFRA-002) and deployment (INFRA-007)
  - Layer-boundary rules (INFRA-010)
---

## Context
The walking skeleton of the stack approved in ADR 0001. Its one behaviour is a
health surface that proves the logging contract (`CLAUDE.md` section 4). The
commands defined here are the ones CI and agents run later, so local and CI
checks never diverge.

## Acceptance criteria

```gherkin
# AC-1
Scenario: The quality commands exist and pass on a clean checkout
  Given a clean checkout with dependencies installed from the committed lockfile
  When the developer runs the typecheck, lint and test commands
  Then each command exits with code 0
  And the three commands, the pinned runtime version and the install command are recorded in CONTEXT.md section 5

# AC-2
Scenario: The strictest typing is enforced and a test proves it
  Given a fixture that uses the stack's untyped escape hatch (for example any in TypeScript) kept outside the typecheck and lint scope
  When the developer runs the test command
  Then a test runs the project's lint configuration over the fixture and passes only if the rule that forbids the escape hatch reports it

# AC-3
Scenario: The health surface answers with a structured log
  Given the app is running locally
  When the health endpoint (or the smoke command, for an app without one) is called
  Then the response reports status "ok"
  And one JSON log line is written with timestamp, level, trace_id, event_name "health_checked" and duration_ms

# AC-4
Scenario: Running the app leaves the working tree clean
  Given a clean checkout with dependencies installed
  When the developer starts the app in development mode and stops it
  Then git status reports no untracked or modified file
```

## Notes
- Prune if: the project is a library or a command-line tool with no runtime surface → keep AC-1, AC-2 and AC-4 and replace AC-3 with a smoke command that emits one structured log line.
- Pin the runtime version and commit the lockfile.
- A rule proven only by hand is silently weakened by the next configuration change: AC-2 is an automated regression test on purpose. Removing one explicit rule may not trip it when a preset enables the same rule; assert the rule ID the preset reports.
- Dev tooling often writes untracked files (generated instructions, caches): ignore them or switch the generation off, and record the choice in the PR description (AC-4).
- The test for AC-3 asserts the log fields, not only the response.

## Open questions
