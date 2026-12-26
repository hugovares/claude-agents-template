---
id: CART-210
title: Card whose question is checked
type: feature
spec: sample
epic: CART
release: R2
priority: should
size: S
status: todo
depends_on: []
story:
  as_a: shopper
  i_want: to apply a coupon to my cart
  so_that: I pay the promotional price
analytics_events: [coupon_applied]
out_of_scope:
  - Coupon administration
---

## Context
Fixture card for the cards-status tests.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Valid coupon is applied
  Given a cart with subtotal R$ 100,00 and coupon "DEZ" worth 10%
  When the shopper applies "DEZ"
  Then the cart total is R$ 90,00

# AC-2
Scenario: Unknown coupon is rejected
  Given a cart with subtotal R$ 100,00
  When the shopper applies "NOPE"
  Then the cart shows "Cupom inválido"
```

## Open questions
- [x] Which coupon provider? Answered.
