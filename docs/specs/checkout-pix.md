# Spec: checkout-pix

> Example, shipped with the template as documentation only: `scripts/install.sh` does not copy
> it. It is the spec that `examples/cards/CHK-003-pay-with-pix-in-sandbox.md` names.

## What it does today
At checkout a shopper chooses Pix and receives a QR code and a copy-paste code for the discounted
amount, against the payment gateway's sandbox only. A valid payment webhook marks the order as paid
exactly once, an invalid signature is rejected, and an expired charge releases the order.

## Behaviours
| Behaviour | Cards | AC IDs | Test file |
| --- | --- | --- | --- |
| Choosing Pix creates a charge with the discounted amount | CHK-003 | AC-1 | tests/checkout/pix-charge.test.ts |
| A valid payment webhook marks the order paid exactly once | CHK-003 | AC-2 | tests/checkout/pix-webhook.test.ts |
| A webhook with an invalid signature is rejected | CHK-003 | AC-3 | tests/checkout/pix-webhook-signature.test.ts |
| An expired Pix charge releases the order | CHK-003 | AC-4 | tests/checkout/pix-expiry.test.ts |

## Known limits
- Sandbox only until release R5; no real money moves.

## Out of scope
- Card payments and installments (CHK-004) and refunds (ADM-006).
