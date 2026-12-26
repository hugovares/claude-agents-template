---
id: CAT-002
title: Browse products by category with price and Pix price
type: feature
spec: catalog-browsing
epic: CAT
release: R1
priority: must
size: M
status: todo
depends_on: [CAT-001]
story:
  as_a: shopper on a mobile phone
  i_want: to open a category such as earrings and see its products with prices
  so_that: I can quickly find a piece I like within my budget
nfr: [NFR-PERF-01, NFR-PERF-02, NFR-A11Y-01, NFR-OBS-01]
analytics_events: [category_viewed, product_list_item_clicked]
out_of_scope:
  - Filters by price, color or finish (CAT-005)
  - Site search (CAT-006)
  - Sub-category pages such as "Brinco Pequeno" (CAT-003)
---

## Context
The current store exposes six categories (Brinco, Colar, Anel, Pulseira,
Marcador de Taças, Chaveiro). Catalog data comes from the import in CAT-001.
Pix price is the card price with the Pix discount from the store settings.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Category page lists only that category's available products
  Given the catalog has 12 products in category "Brinco" and 3 of them are out of stock
  When the shopper opens the "Brinco" category page
  Then 12 product cards are shown, ordered by newest first
  And each out-of-stock card shows the label "Esgotado"

# AC-2
Scenario: Each product card shows card price and Pix price
  Given a product priced at R$ 100,00 and a Pix discount of 5% in store settings
  When the shopper opens its category page
  Then the card shows "R$ 100,00" and "R$ 95,00 no Pix"
  And the card shows "5x de R$ 20,00 sem juros"

# AC-3
Scenario: Large categories are paginated
  Given category "Colar" has 30 products
  When the shopper opens the "Colar" category page
  Then 24 products are shown on the first page
  And a link to page 2 is present and returns the remaining 6 products

# AC-4
Scenario: Unknown category returns a helpful not-found page
  Given no category with slug "relogio" exists
  When the shopper opens "/categoria/relogio"
  Then the response status is 404
  And the page shows links to all existing categories

# AC-5
Scenario: Viewing a category emits analytics without PII
  Given the shopper opens the "Anel" category page
  When the page finishes rendering
  Then exactly one "category_viewed" event is emitted with property category_slug "anel"
  And the event contains no e-mail, name, or IP address
```

## Notes
- Installment count and Pix discount come from store settings, never hard-coded.
- Product images served from the CDN in responsive sizes (supports NFR-PERF-01).

## Open questions
