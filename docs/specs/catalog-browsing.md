# Spec: catalog-browsing

> Example, shipped with the template as documentation only: `scripts/install.sh` does not copy
> it. It is the spec that `examples/cards/CAT-002-browse-products-by-category.md` names. Copy
> `TEMPLATE.md` for a real one.

## What it does today
A shopper on a phone opens a category such as earrings and sees its available products, each with
the card price and the Pix price. Large categories are paginated. An unknown category shows a
helpful not-found page. Viewing a category emits an analytics event without personal data.

## Behaviours
| Behaviour | Cards | AC IDs | Test file |
| --- | --- | --- | --- |
| A category page lists only that category's available products | CAT-002 | AC-1 | tests/catalog/category-listing.test.ts |
| Each product shows the card price and the Pix price | CAT-002 | AC-2 | tests/catalog/product-prices.test.ts |
| Large categories are paginated | CAT-002 | AC-3 | tests/catalog/category-pagination.test.ts |
| An unknown category returns a not-found page | CAT-002 | AC-4 | tests/catalog/category-not-found.test.ts |
| Viewing a category emits `category_viewed` with no PII | CAT-002 | AC-5 | tests/catalog/category-analytics.test.ts |

## Known limits
- No filters by price, color or finish (CAT-005) and no site search (CAT-006).

## Out of scope
- Sub-category pages such as "Brinco Pequeno" (CAT-003).
