---
id: CHK-003
title: Pay for an order with Pix through the gateway sandbox
type: feature
spec: checkout-pix
epic: CHK
release: R2
priority: must
size: M
status: todo
depends_on: [CHK-001, CHK-002]
critical: true
story:
  as_a: shopper at checkout
  i_want: to pay with Pix using a QR code and copy-paste code
  so_that: I get the Pix discount and my order is confirmed right after paying
nfr: [NFR-SEC-01, NFR-SEC-02, NFR-LGPD-01, NFR-OBS-01]
analytics_events: [payment_method_selected, payment_succeeded, payment_failed]
external_services: [payment-gateway-sandbox]
out_of_scope:
  - Card payments and installments (CHK-004)
  - Refunds (ADM-006)
  - Real money — sandbox only until R5
---

## Context
Pix is the cheapest method for the store and carries a discount for the shopper.
The payment gateway generates the charge; our system never stores bank data.
Payment confirmation arrives by webhook and is the only thing that marks an
order as paid.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Choosing Pix creates a charge with the discounted amount
  Given an order with subtotal R$ 200,00, shipping R$ 0,00 and a Pix discount of 5%
  When the shopper selects "Pix" and confirms
  Then a Pix charge of R$ 190,00 is created in the gateway sandbox
  And the page shows a QR code and a "Copiar código Pix" button
  And the order status is "awaiting_payment"

# AC-2
Scenario: A valid payment webhook marks the order as paid exactly once
  Given an order in status "awaiting_payment" with a sandbox Pix charge
  When the gateway sends the "paid" webhook twice with a valid signature
  Then the order status becomes "paid"
  And exactly one "payment_succeeded" event is emitted
  And stock for each item is decremented exactly once

# AC-3
Scenario: A webhook with an invalid signature is rejected
  Given an order in status "awaiting_payment"
  When a "paid" webhook arrives with an invalid signature
  Then the response status is 401
  And the order status remains "awaiting_payment"
  And a log line with event_name "webhook_rejected" and level "warn" is recorded

# AC-4
Scenario: An expired Pix charge releases the order
  Given an order whose Pix charge expired without payment
  When the expiration webhook is received
  Then the order status becomes "expired"
  And a "payment_failed" event is emitted with reason "expired"
  And reserved stock is released
```

## Notes
- Amounts handled in integer cents end to end; no floating point.
- Webhook handler must be idempotent by gateway event ID (AC-2).
- `critical: true` → mutation testing on the order/payment domain module.

## Open questions
- [ ] Which payment gateway? Must offer Pix + card installments, hosted checkout or tokenization, and a sandbox. (blocking for CHK-001)
