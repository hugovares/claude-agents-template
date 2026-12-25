---
id: INFRA-007
title: Provision protected staging and preview environments
type: infra
epic: INFRA
release: R0
priority: must
size: M
status: todo
depends_on: [INFRA-001, INFRA-005]
story:
  as_a: developer
  i_want: every pull request to get a preview deployment and main to deploy to staging
  so_that: I can see each change running before it is merged, without exposing it or production data
nfr: [NFR-SEC-02, NFR-COST-01, NFR-OBS-01]
pipeline: [PIPE-DEPLOY-02, PIPE-DEPLOY-05, PIPE-IAC-03]
external_services: [hosting-platform, database-provider]
out_of_scope:
  - The production environment and the real domain (go-live decision)
  - Database schema and migrations (INFRA-008)
  - A database per preview (only when a preview must write data; PIPE-DEPLOY-04)
---

## Context
The IaC project creates the hosting project linked to the repository and the
staging database, and wires the connection into the hosting environment. During
the proof of concept staging and previews are not public: a public copy of an
unfinished product is noise in search results and a risk of confusing real users.
Previews run unreviewed pull request code, so they must never see production data.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Resources are created only from code
  Given infra/ with the hosting and database modules
  When the human runs the apply and then the plan again
  Then the hosting project and the database exist with the names from ADR 0001 and in the regions it states
  And the second plan reports "No changes"

# AC-2
Scenario: Main deploys to staging
  Given a merge to main
  When the deployment finishes
  Then an HTTPS GET to the health endpoint on the staging domain, carrying the automation credential, returns status 200
  And the credential comes from the IaC project, never from the repository

# AC-3
Scenario: A pull request gets a protected preview
  Given an open pull request
  When its preview deployment finishes
  Then the preview URL is posted on the pull request
  And an unauthenticated GET to the preview returns 401 or a redirect to a login page

# AC-4
Scenario: Staging is neither public nor indexed
  Given the deployed staging environment
  When an unauthenticated GET is sent to the staging home page
  Then the response is 401 or a redirect to a login page
  And every response served by the app carries the header X-Robots-Tag: noindex

# AC-5
Scenario: Previews never receive production data or credentials
  Given a preview deployment of a pull request
  When its environment variables and build log are inspected
  Then no database connection string is set for the preview environment
  And a search of the repository tree and of the CI logs for the staging connection string finds no match
```

## Notes
- Prune if: the project is deployed nowhere (a library, a command-line tool) → remove this card and the cards that depend on it; if the hosting is configured only through the platform's UI, keep AC-2 to AC-5 and drop AC-1 (and INFRA-005 with it).
- AC-5 bakes in a lesson: previews first inherited the staging database until someone checked. A non-production environment with no database configured fails closed (a route that needs it returns an error; health still answers); it never falls back to another environment's database (PIPE-DEPLOY-02).
- When the platform deploys from its own Git integration, keep deploy credentials out of CI (PIPE-DEPLOY-05).
- The platform's own login page is out of reach of app headers, so AC-4 covers responses served by the app.
- Free plans without a payment method attached satisfy `NFR-COST-01`; record in CONTEXT.md which plans have none. Whether the free plan accepts deployment protection is unverified until the human applies: if it does not, stop, because the alternative costs money (a human decision).

## Open questions
