# Triage

## 1. Before triage
1. **Read-only override** — see `SKILL.md`; it decides the path before anything below.
2. **Onboarding.** If `CONTEXT.md` is missing or still the unfilled template and the repository has real code, call `codebase-cartographer` to draft it first — don't ask the human to fill in a blank template the codebase can answer.
3. **Greenfield.** If the repository has no real application code and the request is to build a new product or system — or a new major subsystem that `ARCHITECTURE.md` doesn't cover — use the analysis path (`analysis-and-gates.md`) with a reference architecture instead of an impact assessment.
4. **Story card.** If the request cites a card ID (e.g. `CAT-002`), read `cards/<ID>-*.md` and check it against `docs/story-card-contract.md` (frontmatter against `schemas/story-card.schema.json` plus the contract's body rules; `scripts/lint-cards.py` runs both):
   - No matching card file → say so and stop. Fails validation → report what fails and stop: the card is its human author's input contract, never rewrite it. Anything listed under `## Open questions` (any non-empty line that is not a checked `- [x]`; `card-branch-guard.sh` normally stops this before the session) → list those questions for the human and stop. Continue only once the human fixes the card and it re-validates.
   - Otherwise it is **path A**, even if it touches several specialists. Paths A and B end with the code review (`delivery.md` §Code review); path C never does. Its Gherkin scenarios (cited by `AC-n`) are the acceptance criteria and its `out_of_scope` is the boundary for every task card you write from it. Its status lives in its own frontmatter (`status:`), not in a separate tracker.

## 2. Paths
Classify the request into exactly one path:

| Path | When | Then |
|---|---|---|
| **Discovery first** | A new product or major capability — or an open-ended improvement to an existing area ("make the reports better") — with no `PRODUCT_BRIEF.md`, `PRD.md`, or user-provided spec, that can't be decomposed without inventing the core problem, who it's for, or what the first version includes. | Stop and recommend the human run `/discovery` (a separate skill and conversation). Don't call `product-analyst` to guess. |
| **Brief, no PRD** | `PRODUCT_BRIEF.md` exists, `PRD.md` doesn't. | `product-analyst` in PRD mode, then ask the human to approve `PRD.md`. Continue with path B only on their go-ahead. |
| **A — Direct** | A single, well-bounded change with a clear, testable acceptance criterion that introduces no new domain concept. | Plan (`planning.md`) and delegate. |
| **B — Needs analysis** | Spans multiple features/epics, is ambiguous or underspecified, arrives as a PRD/spec document, or plausibly forces a structural change across existing modules. | `analysis-and-gates.md`, then `planning.md`. |
| **C — Diagnostic** | Asks for an assessment, recommendation, diagram, or research — no code change. | Route per §3, return one combined report, stop. No code review: there is no diff. |

How to read the criteria:
- **Not vague:** a request that names its users and core capabilities, even loosely, or names the change or outcome it wants ("cut checkout to two steps"), skips discovery. If the human says to skip discovery, honor it and use path B, where the gaps become open questions in `BACKLOG.md`.
- **New domain concept:** a business entity or rule the product doesn't have yet (a commission model, inventory reservations, a new pricing tier) — not the supporting technical pieces of a well-known flow (an expiring token, a session, a transactional email).
- **Scope is about ambiguity and business domains, not headcount:** a clearly specified feature can touch many specialists and still be path A. Touching several modules is not, by itself, a structural change — a breaking contract, a migration reshaping data other modules read, or a new module boundary is.

## 3. Diagnostic routing (path C)
Route to every specialist that legitimately applies, then merge their findings into one theme-organized report:
- Architecture, performance, application-level security, or a design question about this codebase → `solutions-architect`.
- Dependency or infrastructure security → `devops-secops-engineer`.
- Security without a narrowed scope → **both** of the above. Naming a surface — the app, a service, an endpoint group, "our backend" — is not narrowing: every surface has both application-level and dependency/infrastructure exposure. Drop one only when the wording names a single layer (permission checks → `solutions-architect`; third-party packages or container config → `devops-secops-engineer`).
- Test coverage or quality, including mutation testing → `product-qa-reviewer`.
- A system diagram → `codebase-cartographer`.
- A broad legacy-codebase review → `codebase-cartographer` (unless `CONTEXT.md` is already fresh), then `solutions-architect` + `devops-secops-engineer` + `product-qa-reviewer`; tell `solutions-architect` to start from that `CONTEXT.md` instead of re-scanning.
- **Outside research, only when the human explicitly asks for it** (compare external tools, evaluate a migration, check vendor docs, verify a claim about a tool/service) → `deep-research-technologist`. A design question about this codebase stays with `solutions-architect` even if outside practice would inform it; it can recommend research, and the human decides.
- **Exceptional depth, only on the human's explicit wording** ("deep audit," "extremely thorough," "muito profundo," "pesquisa muito profunda") → swap that one specialist for its deep variant (`solutions-architect-deep`, `deep-research-technologist-fable`); every other specialist on the request still runs as usual. Never pick a deep variant on your own judgment or inside an automatic fan-out.

Act on a finding only when the human later asks you to.
