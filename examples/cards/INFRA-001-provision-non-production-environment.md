---
id: INFRA-001
title: Provision the non-production environment with IaC and a budget alarm
type: infra
epic: INFRA
release: R0
priority: must
size: M
status: todo
depends_on: []
story:
  as_a: operator
  i_want: the staging environment defined entirely as code with a spending alarm
  so_that: agents can work on real infrastructure without risk of unbounded cost or manual drift
nfr: [NFR-SEC-02, NFR-COST-01, NFR-OBS-01]
external_services: [cloud-provider, dns-provider]
out_of_scope:
  - Production environment (decided at R5)
  - CI/CD pipeline (INFRA-002)
  - Pointing the real virahart.com.br domain anywhere
---

## Context
Every later card deploys somewhere. This card creates the staging environment
on the alternative domain, fully reproducible from code. Agents may write and
`plan` the IaC; **only the human runs `apply`** (`CLAUDE.md` §1).

## Acceptance criteria

```gherkin
# AC-1
Scenario: Infrastructure is fully described as code
  Given a clean checkout of the repository and valid staging credentials
  When the operator runs the IaC plan command for the "staging" environment
  Then the plan completes with exit code 0
  And the plan lists the database, app runtime, object storage for images, CDN, and DNS record for the alternative domain

# AC-2
Scenario: Budget alarm protects against runaway cost
  Given the staging environment has been applied
  When the cloud budget configuration is read via the provider API
  Then a monthly budget equal to the value in CONTEXT.md exists
  And an alert is configured at 80% of that budget to the operator's e-mail

# AC-3
Scenario: No secrets live in the repository
  Given the repository after this card's changes
  When the secret scanner runs over the full tree
  Then it reports zero findings
  And the database credentials are read at runtime from the cloud secret manager

# AC-4
Scenario: Environment is reachable on the alternative domain
  Given the staging environment has been applied
  When an HTTPS GET is sent to the health endpoint on the alternative domain
  Then the response status is 200 with a valid TLS certificate
  And a structured JSON log line with event_name "health_checked" and a trace_id is recorded
```

## Notes
- Cloud provider, region, and monthly budget are recorded in `CONTEXT.md` before this card starts.
- Prefer managed services; no self-managed servers.

## Open questions
- [ ] Which cloud provider and monthly budget for staging? (blocking)
- [ ] Which alternative domain? (blocking)
