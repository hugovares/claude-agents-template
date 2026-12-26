# Spec: <capability>

> Living specification of one capability (for example `catalog-browsing`), kept in
> `docs/specs/<capability>.md`. A feature card names it with `spec: <capability>` in its
> frontmatter. It says what the capability does **today**, not what it once planned to do:
> the implementing specialist updates it in the same card's work, `product-qa-reviewer`
> checks it matches what was delivered (Definition of Done), and `scripts/lint-cards.py`
> requires that it exists once the card leaves `todo` and that it mentions a `done` card's ID.
> Contract: `docs/story-card-contract.md` §11. Delete this note in a real spec.

## What it does today
<Two to five sentences, in product terms: who uses the capability and what they can do.>

## Behaviours
> One row per observable behaviour. The test file is the proof: it carries the AC ID in a test
> name or tag (test-first, contract §11). A behaviour changed by a later card keeps its row,
> with the newest card first in the Cards column.

| Behaviour | Cards | AC IDs | Test file |
| --- | --- | --- | --- |
| <e.g. A category page lists only that category's available products> | <CAT-002> | <AC-1> | <tests/catalog/category.test.ts> |

## Known limits
- <What it does not handle well yet, with the card or decision that will, if any.>

## Out of scope
- <What this capability deliberately does not do, so nobody assumes it does.>
