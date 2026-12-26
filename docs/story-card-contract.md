# Story Card Contract — v0.1

This document defines the **input contract** for the agentic development flow.
Every unit of work enters the system as a story card that follows this contract.
A card that fails validation never reaches an implementation agent.

> Language rule (from `CLAUDE.md` §2): cards are written in English. User-facing
> strings that will appear in the product (Portuguese) are quoted verbatim inside
> the acceptance criteria, e.g. `"Adicionado ao carrinho"`.

---

## 1. File format

- One card per file: `cards/<ID>-<slug>.md`
- YAML frontmatter (validated against `schemas/story-card.schema.json`)
- Markdown body with fixed sections (validated by the card linter)

## 2. Frontmatter fields

| Field | Required | Rule |
|---|---|---|
| `id` | yes | `<EPIC>-<NNN>`, e.g. `CAT-002`. Never renumbered. |
| `title` | yes | Imperative, ≤ 80 chars. |
| `type` | yes | `feature` · `infra` · `spike` · `chore` |
| `epic` | yes | One of the epic codes in §5. |
| `release` | yes | `R0` … `R5` (see §6). |
| `priority` | yes | `must` · `should` · `could` |
| `size` | yes | `S` · `M`. **`L` is not allowed — split the card.** |
| `status` | yes | `todo` · `in_progress` · `done` · `blocked` |
| `depends_on` | yes | List of card IDs (may be empty). No cycles. |
| `critical` | no | `true` → mutation testing required in the DoD (money, permissions, stock), and test-first (§11). |
| `spec` | feature: yes | Capability the card belongs to, kebab-case (`catalog-browsing`): names the living spec `docs/specs/<spec>.md` (§11). The file must exist once the card's status is not `todo`, and mention the card's ID once it is `done`. |
| `story` | yes | `as_a`, `i_want`, `so_that`. Infra cards use `developer` or `operator`. |
| `nfr` | no | IDs from the NFR baseline (§4). Cards reference, never restate. |
| `pipeline` | no | IDs from the pipeline baseline (`docs/pipeline-baseline.md`), e.g. `PIPE-WFSEC-04`. For cards that create or change CI/CD, workflows or IaC: the principles the card applies. Cards reference, never restate; not `nfr`, which is for product requirements. `lint-cards.py` rejects an ID the baseline doesn't define. |
| `analytics_events` | feature: yes | Events this card must emit (§7). Empty or absent only with `analytics_none_reason`. |
| `analytics_none_reason` | feature without events: yes | Why this feature emits no analytics event. Required when `analytics_events` is empty or absent. |
| `external_services` | no | Services touched. **Sandbox/test mode only** until release R5. |
| `out_of_scope` | yes | At least one line. Forces an explicit boundary. |

## 3. Body sections (in this order)

1. `## Context` — why this card exists, 2–5 lines.
2. `## Acceptance criteria` — Gherkin scenarios, each with a stable ID:
   ```gherkin
   # AC-1
   Scenario: <name>
     Given <state>
     When <action>
     Then <observable outcome>
   ```
3. `## Notes` — optional hints, links, decisions already taken.
4. `## Open questions` — **required, may be empty**; must be empty before the card can move to `in_progress`. Strict rule, used by `lint-cards.py`, `cards-status.py` and `card-branch-guard.sh`: every non-empty line under it that is not a checked item (`- [x]` or `- [X]`) is open. A plain bullet, a sentence, an HTML comment or a placeholder counts, and so does a continuation line under a checked item, so write each checked item on one line.

### Acceptance criteria rules

- **2 to 5 scenarios per card.** More than 5 → split the card.
- Every `Then` must be **observable by an automated test** (HTTP response, DOM state,
  DB row, emitted event, CLI/plan output).
- **Banned vague terms** in `Then` lines (linter rejects them): `fast`, `quickly`,
  `user-friendly`, `intuitive`, `nice`, `properly`, `correctly`, `etc`, `and so on`,
  `should work`. Use a number or a reference to an NFR ID instead.
- Infra cards: `Then` is verified by IaC `plan` output, a smoke test, or a
  cloud API read — never by "the resource exists" without a check.
- No secrets, credentials, or real customer data in any card.

### Pipeline baseline (referenced by ID, like the NFRs)

Principles for CI/CD, workflow security, IaC, deploy, review, protection of `main`, observability and cost live in `docs/pipeline-baseline.md`, each as `PIPE-<AREA>-NN` with a level: `core` (security; a deviation needs a human decision recorded in `CONTEXT.md` §6), `recommended` or `optional`. A card that asks for a workflow or IaC change lists the IDs it applies in `pipeline`, and its criteria cite them instead of restating them.

## 4. NFR baseline (defined once, referenced by ID)

| ID | Requirement |
|---|---|
| `NFR-PERF-01` | Product and listing pages: LCP ≤ 2.5 s on mobile (Lighthouse, throttled 4G). |
| `NFR-PERF-02` | API p95 latency ≤ 300 ms for catalog reads under 20 RPS. |
| `NFR-A11Y-01` | WCAG 2.1 AA on all customer-facing pages (axe: zero serious/critical). |
| `NFR-SEC-01` | No card data ever touches our servers (hosted checkout / tokenization only). |
| `NFR-SEC-02` | Secrets only in the cloud secret manager; never in repo, logs, or cards. |
| `NFR-LGPD-01` | Personal data minimized, consent recorded, deletion on request possible. |
| `NFR-OBS-01` | Structured JSON logs per `CLAUDE.md` §4 on every route, worker and handler. |
| `NFR-COST-01` | Non-production monthly cloud spend ≤ the budget in `CONTEXT.md`, with an alarm at 80%. |

## 5. Epics

| Code | Epic |
|---|---|
| `INFRA` | Environments, IaC, CI, domain, observability plumbing |
| `CAT` | Catalog: products, variants, categories, collections, search |
| `CART` | Cart and coupons |
| `CHK` | Checkout, payment (Pix, card installments), order creation |
| `SHIP` | Shipping quote by CEP, free-shipping rules, tracking |
| `ACC` | Customer accounts and order history |
| `ADM` | Back-office: products, orders, stock |
| `MKT` | Newsletter, best sellers, promotions, testimonials |
| `CONT` | Institutional pages (care, returns, warranty, privacy, terms) |

## 6. Releases

| Release | Goal | Exit criterion |
|---|---|---|
| `R0` | Walking skeleton | One page deployed on the alternative domain via CI, tests + gates green, logs flowing. |
| `R1` | Browsable catalog | Imported real catalog is browsable by category/collection, meets `NFR-PERF-01`. |
| `R2` | Buy in sandbox | Cart → checkout → Pix and card **sandbox** payment → order recorded. |
| `R3` | Shipping | Quote by CEP, free shipping over threshold, flat rate fallback. |
| `R4` | Operate | Back-office for orders and stock; customer accounts. |
| `R5` | Go-live decision | Human decision gate. Not automated. |

## 7. Analytics events

- Naming: `object_action`, snake_case, past tense: `product_viewed`, `cart_item_added`,
  `checkout_started`, `payment_succeeded`.
- Every event carries: `event_name`, `timestamp`, `session_id`, `trace_id`, and
  only the properties listed in the card. **No PII in event properties.**
- The funnel `product_viewed → cart_item_added → checkout_started → payment_succeeded`
  must be complete by the end of `R2` — it is the primary product metric (conversion).

## 8. Card lifecycle

```
todo ──(linter passes, no open questions, deps done)──► in_progress
in_progress ──(acceptance tests green, gates green, QA pass)──► done
in_progress ──(QA PENDING-PLATFORM: human runs the proof steps, then sets done)──► done
any ──(2 QA rejections or external blocker)──► blocked  (human decides)
```

A criterion that only proves itself on the real platform (a CI workflow, a deploy, an
external API) gets the QA verdict `PENDING-PLATFORM` with exact proof steps for the human,
not PASS. Until every such criterion is proven, the card stays `in_progress`; the human
sets `done` after the proof. Proofs that depend on git history run on a throwaway branch
that is never merged.

## 9. Human review depth

The `code-reviewer` gate (`.claude/skills/orchestrate/reference/delivery.md` §Code review) reviews the whole card diff before the draft PR, so the human reads the PR's "Risk summary" and "Code review" sections instead of the whole diff — except where the risk is high:
- `critical: true`, a migration, or a change touching infra or secrets → **deep read**: the diff in full, plus the review section.
- Anything else → read the risk summary and the review section; open the diff where they point.
- **Calibration by sample:** the human reads 1 in 5 PRs in full regardless of depth and compares it with the review. A defect the review missed is recorded in that entry's `review_escaped` (`SESSION_LOG.md`); a pattern of misses changes the rubric in `.claude/agents/code-reviewer.md`, not the sampling.
- Ready is not approval: merging waits for that reading.

### 9.1 Review inbox and triage

Review findings that don't trigger rework must not get lost. `REVIEW_INBOX.md` (project root, from `REVIEW_INBOX.md.template`) collects them; its line format is documented once, in that file's header, and its item lines are written only by `scripts/review-inbox.py`.
- **What enters:** the local `code-reviewer`'s MINOR and DOUBT (after any verdict: the session pipes the final block in — delivery.md §Code review step 6) every finding of the optional CI reviewer, captured at the start of the next session (`capture-ci`, session-protocol.md §Start), and the gaps of `/assess-pipeline` (source `baseline`, below). A local BLOCKER or MAJOR never enters: it goes back for rework.
- **Baseline gaps:** the human-invoked `/assess-pipeline` skill compares an existing project with `docs/pipeline-baseline.md` and records each gap through `scripts/review-inbox.py add --source baseline`: a `core` gap as MAJOR, a `recommended` gap as MINOR, never BLOCKER; `optional` gaps appear only in its printed table. The item's card and ref are `-` (so a re-run never marks the gap `repeated`) and its `file:line` is the evidence (or the file that should hold the missing piece); a gap already open or triaged is not captured again. A deviation recorded in `CONTEXT.md` §6 is not a gap. Re-running adds no duplicates (the dedup below). Same rule as the others: the skill captures, only the human triages, and it never creates a card or changes a workflow.
- **CI comment contract** (the script parses it; a CI reviewer prompt must emit it): the comment's first line is `CI review:`, the second `FINDINGS: blocker=<n> major=<n> minor=<n> doubt=<n>`, then one line per finding, in the code-reviewer's format: `- [SEVERITY] <file:line> — <problem> — <why> — <fix>` (`— owner: <agent>` optional). Other lines are ignored with a warning count. Never quote a secret, token or personal data value in a finding; cite only file:line and the kind of data.
- **CI comment author:** `capture-ci` reads only comments whose author login is allowed — by default `github-actions`, what `gh` reports for a comment posted with the workflow's `GITHUB_TOKEN`; override with `--ci-author <login>` (repeatable) or `REVIEW_INBOX_CI_AUTHORS` (comma-separated). A `CI review:` comment from anyone else is ignored with a warning naming the author, because its findings are committed to `REVIEW_INBOX.md` and read by later agent sessions, so any commenter could otherwise forge them. Limit: every workflow of the repository that comments with `GITHUB_TOKEN` shares that login — acceptable, since adding a workflow needs write access.
- **Local capture:** the session passes the `code-reviewer` block(s) to `add-local` verbatim. A round-1 MINOR or DOUBT that round 2 marks `[RESOLVED]` is not captured (an unresolved one is); `add-local` warns when a block's `FINDINGS:` counts differ from the finding lines it parsed (the block was edited or truncated) and still records what it parsed.
- **Agents capture, the human decides.** Only the human turns an item into a card; no agent triages, promotes or discards. The CI pipeline never writes the inbox (it stays read-only): capture runs locally.
- **Dedup:** the same file and the same normalized problem (the text before the first ` — `; why and fix aren't compared) as an open item adds no line; the item is marked `repeated` with the new card and PR or commit. A repeated item is the signal that a lint rule or a test is worth adding. Deterministic dedup only catches the same problem worded the same way; the human spots paraphrased repeats during triage and merges them.
- **Cadence:** triage at the end of each release, or earlier when `scripts/review-inbox.py status` (also the last lines of `scripts/cards-status.py`) says `triage due`: more than 10 open items, or any repeated item. Budget about 1 tech-debt card per 4–5 product cards. Every item ends in exactly one outcome, recorded with `scripts/review-inbox.py triage RI-NNN`: `--promoted <CARD-ID>`, `--discarded <reason>` or `--merged RI-NNN` (a duplicate of another item).
- **Promotion:** the human may ask `product-analyst` to draft the card from the item; the human reviews, lints and commits it like any card.

## 10. Definition of Done (applies to every card)

- Acceptance tests generated from the card's scenarios, written **before**
  implementation (`type: feature` or `critical: true`: one or more tests per AC ID, red checkpoint
  `test(<ID>): failing tests for AC-…`, `RED-OK` from `product-qa-reviewer`) and unchanged since
  they were locked, unless a `Test-change:` trailer records an approved change — proven by
  `scripts/tdd-check.py --card <ID>` (§11). Other types record `tdd: exempt`.
- Feature cards: the living spec `docs/specs/<spec>.md` is updated in the card's work and matches
  what was delivered (`product-qa-reviewer` checks it); it mentions the card ID.
- Any edit after a `product-qa-reviewer` PASS, small fixes included, went back to QA for the
  affected criteria before the next checkpoint.
- All gates green: typecheck, lint, unit + acceptance tests.
- `critical: true` → mutation score ≥ 70% on the touched domain module.
- Listed `analytics_events` emitted and covered by a test.
- Code review: `APPROVED`, `SKIPPED` (docs-only diff), or round 2 ended with no BLOCKER or MAJOR open; MINOR and DOUBT findings listed in the PR and captured in `REVIEW_INBOX.md` (§9.1).
- Card `status` updated in its frontmatter; `SESSION_LOG.md` entry added; checkpoint commit on the agent work branch.

## 11. Test-first and living specs

**Scope.** Mandatory for a card with `type: feature` or `critical: true`. Every other type
(`infra`, `spike`, `chore`) is exempt, because its proof is often on the platform, and records
`tdd: exempt` in the session metrics.

**Red step.** The first task cards of an in-scope card are **test task cards**, one per
implementing specialist (backend and frontend work → two), all before any implementation card.
Each writes the acceptance tests from the card's Gherkin: one or more tests per `AC-n`, named or
tagged with the AC ID, test files only, no production code. `product-qa-reviewer` gives each one
`RED-OK` or `RED-FAIL` in a clean checkout: every new test fails, and for the right reason (an
assertion or a missing symbol the implementation must provide — not a syntax error, a broken
import of an existing module, or a test that cannot fail). `RED-OK` lists each test and its AC.
A criterion that only proves itself on the platform (`PENDING-PLATFORM`) needs no local test. After
every test card is `RED-OK`, the session makes **one** red checkpoint
`test(<ID>): failing tests for AC-1..AC-n`; then the implementation cards run as usual (QA PASS,
then `feat(<ID>)`).

**Lock.** The test files of the red checkpoint do not change afterwards in the card, unless
`product-qa-reviewer` approves the change (the test was wrong; it was not bent to fit the code).
The commit that changes it then carries a trailer line per file:
`Test-change: <file> — <reason> — approved by product-qa-reviewer`. Changing a locked test without it
is a BLOCKER for `code-reviewer`.

**Mechanical check.** `scripts/tdd-check.py --card <ID> [--base main] [--test-cmd "<cmd>"]...
[--test-path <glob>]... [--install-cmd "<cmd>"]...` (run with the project's Python, it needs `yaml`):
the red checkpoint exists, precedes the first `feat(<ID>)`/`fix(<ID>)`, touches only test files; in
a clean checkout of the red commit at least one test command fails, at HEAD all pass; every file of
the red commit is unchanged at HEAD unless a later commit has its `Test-change:` trailer. Exit 0
prints `tdd: red-proven (...)` or `tdd: exempt (...)`; exit 1 prints one line per problem.
`--test-cmd` is repeatable (unit and end-to-end, for example); without it the script reads every
`- **Run <words> Tests:** `<command>`` bullet of `CONTEXT.md` §5. Default test paths: a `tests/`,
`test/`, `__tests__/`, `e2e/` or `cypress/` directory, `*.test.*`, `*.spec.*`, `test_*.py`,
`*_test.py`, `*_test.go`, `*Test.java`, `*Tests.cs`; add more with `--test-path`. The result goes to
`tdd:` in `SESSION_LOG.md` (`red-proven` | `exempt` | `missing`).

**Living spec.** One file per capability, `docs/specs/<capability>.md`, from
`docs/specs/TEMPLATE.md`: what the capability does today, its behaviours (each with card ID, AC IDs
and test file), known limits, out of scope. A feature card declares it with `spec: <capability>`.
The linter requires the file once the card is not `todo`, and that it mentions a `done` card's ID.
The implementing specialist updates it in the card's work; `product-qa-reviewer` checks it matches
what was delivered. The template's own `docs/specs/catalog-browsing.md` and `checkout-pix.md` are
documentation for the sample cards in `examples/cards/` and are not installed; `docs/specs/`
files in a project belong to the project.

**Sample cards.** `examples/cards/*.md` (`CAT-002`, `CHK-003`, `INFRA-001`) are fragments: they
depend on cards that are not in the set, and `INFRA-001` repeats an ID of `examples/cards/r0/`.
Lint them as `scripts/lint-cards.py --allow-external-deps examples/cards/CAT-002-*.md
examples/cards/CHK-003-*.md`; the `r0/` set lints on its own (its cards are `infra`, exempt).
