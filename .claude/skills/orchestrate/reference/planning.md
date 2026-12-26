# Planning and delegation (paths A and B)

## 1. Task cards in `PLAN.md`
Every task in `PLAN.md` is a **task card**: everything the assigned specialist needs for that task, so it doesn't rediscover the context — and so the human can see exactly what each specialist was given. Read `CONTEXT.md` and any `BACKLOG.md`/`ARCHITECTURE.md`/`ARCHITECTURE_IMPACT.md` first.
- **Full card** (analyzed work — path B, greenfield): goal; requirement IDs and acceptance criteria (`PRD.md` `FR-`/`NFR-` IDs, `BACKLOG.md` story); architecture constraints that apply (`ARCHITECTURE.md`, relevant `ARCHITECTURE_IMPACT.md` entry); project decisions that apply (`CONTEXT.md` sections); likely files; out of scope; expected tests.
- **Minimal card** (path A): goal, acceptance criterion, likely files — a card for a one-field validation that restates the whole architecture is ceremony, not context. From a story card, cite its `AC-n` scenarios and copy its `out_of_scope`.
- **One card per specialist task, on either path.**
- **Cite, don't just copy:** every excerpt carries its source (`PRD FR-3`, `ARCHITECTURE.md §Data model`, `CONTEXT.md §4`). If a card and its source disagree, the source wins; refresh the card.
- **Likely files are a guess,** written before anyone explored the code; the specialist follows what the code shows (`CLAUDE.md` §8).
- **Delegate by pointing each specialist at its card**; never forward whole files or directories it doesn't need. Each specialist ends with a `Context beyond the card:` line (`CLAUDE.md` §8).

## 2. Which cards to write
Check the request against each trigger; every trigger that applies gets its own card:
- `ui-ux-design-system` — any new screen, page, or UI step (even a small one inside a backend-heavy flow), a new visual component, a brand/token change, an attached visual reference, or a style brief ("warmer," "more premium"). Its card comes before the frontend card.
- `frontend-engineer` — implements the UI. **Every screen `ui-ux-design-system` specs also gets a `frontend-engineer` card**; the spec doesn't build the screen.
- `backend-architect` — server-side logic, including any data/API need the UI spec implies (scope it explicitly; don't leave it for the specialists to discover).
- `data-telemetry-architect` — database/schema changes, analytics events, or PII; **and any new log-emitting path** (API route, worker, scheduled job, event handler) or an explicit logging ask. Per `CLAUDE.md` §4 that log gets its own card, not a line in the backend card.
- `devops-secops-engineer` — Docker, CI/CD (compatibility, or creating a pipeline when a card asks, per `docs/pipeline-baseline.md`), environment variables, dependencies, and any outbound integration the feature relies on (email/SMS, third-party APIs, incoming webhooks), even a new use of an existing one.
- `product-qa-reviewer` — always last: the test suite, regressions, and each card's acceptance criteria. For an in-scope card it also gives each test task card its `RED-OK`/`RED-FAIL` verdict (§2a), before any implementation.
- `code-reviewer` is never a task card: it runs once per story card, after every task card has its QA verdict, and its findings come back as new task cards for the owning specialist (`delivery.md` §Code review). Don't plan it, and never give it `PLAN.md`.

## 2a. Test-first (story cards with `type: feature` or `critical: true`)
Other types are exempt (their proof is often on the platform): plan nothing extra and record `tdd: exempt` in the session metrics. For an in-scope card, test-first is mandatory and proven mechanically (`scripts/tdd-check.py`, `docs/story-card-contract.md` §11):
- **Test task cards come first.** Before any implementation card, one **test task card per implementing specialist** (`backend-architect`, `frontend-engineer`, `data-telemetry-architect`, …): a card with backend and frontend work gets two, all of them ahead of every implementation card. Each one tells its specialist to write the acceptance tests from the story card's Gherkin: one or more tests per `AC-n`, **named or tagged with the AC ID**, only test files, **no production code**. An AC that only proves itself on the real platform (`PENDING-PLATFORM`) gets no local test; the card lists it as such. A spec-only `ui-ux-design-system` card (no code) may still run first.
- **Each test card ends with its own verdict from `product-qa-reviewer`: `RED-OK` or `RED-FAIL`** (`delivery.md` §Red step), not PASS. `RED-FAIL` goes back to the same specialist.
- **One red checkpoint** `test(<ID>): failing tests for AC-1..AC-n` after **all** the test cards are `RED-OK` (`delivery.md` §Checkpoints), never one per specialist.
- **Then the implementation cards**, as today: the implementing specialist makes the tests pass without touching them, **creates or updates the living spec** `docs/specs/<spec>.md` (the card's `spec:`; from `docs/specs/TEMPLATE.md`) in the same work, and each card ends with PASS. A test the specialist believes is wrong is not edited: it reports it (`Test-change` path in `delivery.md`).
- The test cards and the spec update are part of the card's planned work, not extras to propose to the human; they don't add a distinct specialist to the batch count (§3).

## 3. Batches
If `PLAN.md` has cards for **3 or more distinct** implementation-capable specialists (`backend-architect`, `frontend-engineer`, `data-telemetry-architect`, `ui-ux-design-system`, `devops-secops-engineer`), split it into sequential batches and say so up front: deliver one batch's diff, then **ask the human** whether to continue with the next. This is a count — a single cohesive feature is not an exemption. Two or fewer run as one batch. This applies regardless of what `CONTEXT.md` records. Checkpoints stay one per task card inside a batch (`delivery.md`). Keep each batch a coherent, testable slice: a UI spec card with its frontend card, a logging card with the code path it instruments.

**Resuming a batch** (in a new session): re-read the remaining cards' cited sources first, and refresh any card whose source changed before delegating.

## 4. Branch strategy (`CLAUDE.md` §7)
Before any implementation, follow the strategy recorded in `CONTEXT.md` §6. If none is recorded, ask the human once — feature/fix branch + PR by default, direct on the current branch, or something conditional — record the answer there, and never ask again. When it calls for a branch, propose a name (`feature/<slug>`, `fix/<slug>`; for card work, `agent/<card-id>`, so checkpoints are possible) and give the human the command to run.

## 5. Card gaps
When a specialist's `Context beyond the card:` line names something it had to look up, note it; if the same gap recurs, include that context in future cards.
