---
id: INFRA-011
title: Protect main on the server and alarm on direct pushes
type: infra
epic: INFRA
release: R0
priority: could
size: S
status: todo
depends_on: [INFRA-003, INFRA-006]
story:
  as_a: operator
  i_want: main protected on the code host and an alarm when it moves without a merged pull request
  so_that: a push made outside this clone cannot reach main without a reviewed pull request and green checks
nfr: [NFR-SEC-02]
pipeline: [PIPE-MAIN-01, PIPE-MAIN-02, PIPE-MAIN-03]
external_services: [github]
out_of_scope:
  - Organization-level settings
  - Settings already managed by INFRA-006
---

## Context
Today `main` is protected only by local layers (the git-guard hook, the pre-push
hook with gitleaks), which an agent's mistake cannot cross but a push from another
clone, the web editor or `--no-verify` can. The alarm detects it; server-side
protection prevents it, but on some plans (for example private repositories on a
free plan) it costs money, so it is the human's decision.

## Acceptance criteria

```gherkin
# AC-1
Scenario: A push to main without a merged pull request raises the alarm
  Given the main-push alarm workflow is on main
  When the workflow runs for a commit pushed to main that belongs to no merged pull request
  Then the workflow run fails and the failure notification reaches the person named in CONTEXT.md section 8

# AC-2
Scenario: Main blocks direct changes
  Given the protection is applied by the human
  When the protection of main is read through the code host's API
  Then direct pushes, force pushes and deletion of main are blocked

# AC-3
Scenario: Main requires green checks
  Given the protection is applied by the human
  When the protection of main is read through the code host's API
  Then the required status checks are exactly the CI jobs of INFRA-002 and INFRA-003
  And the AI review of INFRA-004, if present, is not required
```

## Notes
- Prune if: the plan does not offer server-side protection, or the human accepts the local layers plus the alarm → delete AC-2 and AC-3 and record the decision in CONTEXT.md section 6 (what, why, who decided, until when; PIPE-MAIN-03). Keep AC-1: the alarm is recommended (PIPE-MAIN-02) and costs nothing.
- Start the alarm from the template's `docs/examples/workflows/main-push-alarm.yml`. It detects, it does not undo; turn on notifications for failed workflow runs.
- Agent branches `agent/*` stay unprotected: checkpoints land there freely. Protection as code needs INFRA-006; without it, set it in the code host's UI and record that.
- Prove AC-1 in a throwaway repository, never by pushing to the real `main`; proofs that depend on git history run on a throwaway branch that is never merged.

## Open questions
- [ ] Does the repository's plan offer branch protection, and is it worth its cost, or do the local layers plus the alarm suffice until go-live? (blocking)
