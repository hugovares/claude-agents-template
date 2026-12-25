---
id: INFRA-009
title: Add error tracking and a scheduled uptime probe
type: infra
epic: INFRA
release: R0
priority: should
size: S
status: todo
depends_on: [INFRA-007]
story:
  as_a: operator
  i_want: unhandled errors reported with their trace_id and staging probed on a schedule
  so_that: I learn about failures before a user does
nfr: [NFR-OBS-01, NFR-LGPD-01, NFR-COST-01]
pipeline: [PIPE-OBS-01, PIPE-OBS-02, PIPE-OBS-03, PIPE-OBS-04, PIPE-COST-01, PIPE-COST-02, PIPE-WFSEC-07, PIPE-WFSEC-09]
external_services: [error-tracker, github-actions]
out_of_scope:
  - Product analytics events and funnels
  - Paging and on-call tooling
---

## Context
Error tracking on a free plan, configured from code and used behind a port so
another backend can replace it by configuration, plus a scheduled workflow that
probes the staging health endpoint. Who is notified, and how, is recorded in
CONTEXT.md section 8: an alert nobody receives looks identical to no incident.

## Acceptance criteria

```gherkin
# AC-1
Scenario: An unhandled error is reported with its trace_id and no personal data
  Given staging is deployed with the error tracker's key from an environment variable
  When a test-only route throws an unhandled error
  Then the error tracker records the event with the same trace_id as the JSON log line
  And the event contains no e-mail, name, IP address, request body or header

# AC-2
Scenario: Staging is probed on a schedule within a budget
  Given the uptime workflow on main
  When its schedule and steps are read
  Then it sends an HTTPS GET to the health endpoint and fails the run on any status other than 200 within 5 seconds
  And it runs at most hourly, at a minute other than 0, and sets timeout-minutes

# AC-3
Scenario: A failed probe notifies a named person
  Given the health endpoint returns status 500
  When the uptime workflow runs
  Then the workflow run fails and the failure notification reaches the person named in CONTEXT.md section 8
  And that section also lists the settings only a human can configure, each with the way it was proven

# AC-4
Scenario: The free-plan limits are declared
  Given CONTEXT.md or the stack ADR
  When the limits section is read
  Then it lists the monthly error events, CI minutes and retention the project depends on
  And it names the alarm of NFR-COST-01 that fires before a limit is hit
```

## Notes
- Prune if: an existing observability stack already reports errors with a trace_id and probes the health endpoint → record that in CONTEXT.md section 8 and remove this card; a project with no deployed environment (INFRA-007 pruned) removes it too.
- The test-only route is disabled outside staging and must throw without catching, so AC-1 exercises the real unhandled-error path. Send no personal data: switch the tracker's default personal-data collection off, no IP, the `trace_id` as a tag (PIPE-OBS-02).
- Make the tracker's key a required variable with no default: a plan without it must fail with a clear message instead of planning to destroy the existing value (that would be a false drift, INFRA-005 AC-5).
- If staging is protected (INFRA-007), the probe needs a credential: a repository secret limited to this workflow, masked with `::add-mask::`, never echoed, and the exception recorded in CONTEXT.md section 6.
- A scheduled workflow never cancels a run in flight (PIPE-WFSEC-07) and an hourly probe at an odd minute is enough for most projects (PIPE-COST-01).
- Whether the tracker's free plan needs no card and stops at its quota instead of charging is UNVERIFIED until the human signs up: if either is false, stop (`NFR-COST-01`).

## Open questions
