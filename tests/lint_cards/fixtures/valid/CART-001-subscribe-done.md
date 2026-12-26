---
id: CART-001
title: Subscribe to the newsletter from the footer
type: feature
spec: sample
epic: CART
release: R4
priority: should
size: M
status: done
depends_on: []
story:
  as_a: returning shopper
  i_want: to subscribe to the newsletter with my e-mail
  so_that: I hear about new collections first
nfr: [NFR-LGPD-01]
pipeline: [PIPE-GATE-03, PIPE-WFSEC-04]
analytics_events: [newsletter_subscribed]
out_of_scope:
  - Unsubscribe flow
---

## Context
Fixture card for the story card linter tests.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Valid e-mail is subscribed
  Given the footer newsletter form is visible
  When the shopper submits "ana@example.com"
  Then the response status is 201
  And the form shows "Inscrição confirmada"

# AC-2
Scenario: Invalid e-mail is rejected
  Given the footer newsletter form is visible
  When the shopper submits "not-an-email"
  Then the response status is 422
  And no subscription row is created
```

## Notes
- Consent text comes from store settings.

## Open questions
