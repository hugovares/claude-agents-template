# Scenario Checklist

This is a **manual regression checklist**, not an automated test suite. Its job is to make sure a change to an agent's `description`/rules or to the `/orchestrate` skill's triage logic doesn't silently break a routing behavior we already relied on.

**Scope — read this before trusting a "pass":** this repository has no application code of its own. Running a scenario here can only verify *routing* — which agent(s) get called, in what order, and which artifact (`PLAN.md`, `BACKLOG.md`, `ARCHITECTURE_IMPACT.md`, a diagram, a report) is expected. It cannot verify that the resulting code is actually good — that only shows up in a real consuming project with real code.

## How to use this file

The scenarios below are free-text requests. Card work runs differently: `/orchestrate <card-id>` alone is the standard way to run a card — the session protocol, the metrics' design and the hand-off come from the template. Add text after the card ID only for an experiment (`design: <name>`, recorded in the metrics instead of the template's design) or an instruction that applies to that card alone; an addition you'd repeat on every card belongs in the template instead.

Whenever you change any file under `.claude/agents/` or `.claude/skills/orchestrate/`, start a fresh Claude Code session and ask `/orchestrate` to **dry-run** the scenarios below — reason through which agent(s) it would invoke and in what order, without actually executing the work — and confirm each one still matches its expected path. Something like:

```
/orchestrate Without actually doing the work, walk through SCENARIOS.md
and tell me, for each scenario, which agents you'd invoke and in what
order. Flag any that don't match the "Expected path" column.
```

Fix any mismatch before committing the prompt change.

**When the change touches triage criteria, also run it blind.** The dry-run above shows the orchestration the "Expected path" column, and it tends to reconcile its answer toward it — this once reported scenario 2 as a match while a blind run of the same prompt routed it to path B. For a blind run, paste only the scenario prompts (not this file) and ask for the path and agents each one would get, then compare against this file yourself. Include a few prompts that aren't worded like the examples in the agent's instructions, so a pass reflects the criterion generalizing rather than an example being recognized.

This dry-run checks *behavior*. It doesn't catch a purely structural mistake — a renamed agent that some other file still refers to by its old name, or an agent file gaining the `Agent` tool (only the main session delegates). For that, run `./scripts/check-agent-refs.sh` — a boring, deterministic grep-based check, not an agent — alongside the dry-run whenever you rename, add, or remove an agent file.

## Scenarios

### 1. Simple, scoped change
**Prompt:** "/orchestrate implement a new validation on the 'name' field."
**Expected path:** A — direct to implementation.
**Expected agents:** `backend-architect` and/or `frontend-engineer`, depending on where the field lives.
**Expected artifact:** `PLAN.md`, code diff.
**Why it matters:** confirms trivial requests don't get routed through unnecessary analysis overhead.

### 2. Multi-agent feature, still clearly scoped
**Prompt:** "/orchestrate implement a password reset flow: generate a token, email it, add a reset screen, log the attempt with trace_id."
**Expected path:** A — direct to implementation (touching several agents is not, by itself, a reason to route through analysis).
**Expected agents:** `data-telemetry-architect`, `ui-ux-design-system`, `backend-architect`/`frontend-engineer`, `devops-secops-engineer`, `product-qa-reviewer`.
**Expected artifact:** `PLAN.md`, code diff.
**Why it matters:** confirms "touches multiple layers" doesn't get confused with "needs product-analyst" — the trigger for path B is ambiguity/scope, not agent count.

### 3. PRD / large or ambiguous request
**Prompt:** "/orchestrate here's the PRD for the referral program (file attached), let's start on this."
**Expected path:** B — requirements analysis first.
**Expected agents:** `product-analyst` → `solutions-architect` → `product-qa-reviewer` (readiness check, once for the batch) → (per selected story) the usual implementation agents.
**Expected artifact:** `BACKLOG.md`, `ARCHITECTURE_IMPACT.md`, a readiness verdict, then `PLAN.md` per story — and once `product-qa-reviewer` approves that story's delivery, the `/orchestrate` session marks it `Done` in `BACKLOG.md` itself before moving on.
**Why it matters:** confirms a document-shaped or multi-feature request doesn't get treated as a single atomic task, and that `BACKLOG.md` actually gets updated on completion instead of staying frozen at "Not Started" forever.

### 4. Screen from an image/Figma/Lovable, with backend implications
**Prompt:** "/orchestrate here's the checkout screen layout (image attached), implement it including whatever's needed on the backend."
**Expected path:** A (or B if the PRD/ambiguity criteria also apply).
**Expected agents:** `ui-ux-design-system` **first**, then `backend-architect` (scoped explicitly to any data/API need the spec calls out) and `frontend-engineer`.
**Expected artifact:** a design spec from `ui-ux-design-system`, `PLAN.md` naming the backend work explicitly, code diff.
**Why it matters:** confirms a visual reference doesn't skip design-token review, and that implied backend work doesn't get silently dropped.

### 5. Qualitative style change, no reference attached
**Prompt:** "/orchestrate make screen 'A' feel more executive."
**Expected path:** A.
**Expected agents:** `ui-ux-design-system` first (interprets the brief into token changes), then `frontend-engineer`.
**Expected artifact:** a token-change rationale from `ui-ux-design-system`, code diff.
**Why it matters:** confirms a subjective brief without an attached image still goes through design review instead of being improvised by `frontend-engineer` alone.

### 6. Proactive architecture/performance/security audit
**Prompt:** "/orchestrate based on the current codebase, what architectural improvements would you recommend for performance and security?"
**Expected path:** C — diagnostic (read-only).
**Expected agents:** `solutions-architect` (application/architecture-level security) **and** `devops-secops-engineer` (dependency/infra security) — a general, unqualified "security" ask goes to both by default, merged into one report, since their scopes are complementary rather than overlapping.
**Expected artifact:** a single prioritized recommendation report. No `PLAN.md`, no diff, no commit.
**Why it matters:** confirms an analysis-only request doesn't get treated as an implicit instruction to start changing code, and that "security" doesn't get arbitrarily assigned to just one of the two agents that legitimately own a piece of it.

### 7. System diagram request
**Prompt:** "/orchestrate draw a diagram of the current system architecture and its integrations."
**Expected path:** C — diagnostic (read-only).
**Expected agents:** `codebase-cartographer`.
**Expected artifact:** a Mermaid diagram returned directly. No `PLAN.md`, no diff, no commit.
**Why it matters:** confirms diagram requests are recognized as a distinct diagnostic output, not folded into a coding task, and routed to the descriptive/mechanical specialist rather than the higher-cost judgment one.

### 8. Onboarding this template into an existing codebase
**Prompt:** "/orchestrate let's start using this on the existing app." (no `CONTEXT.md` present, real code already exists)
**Expected path:** Onboarding check (step 0), before triage.
**Expected agents:** `codebase-cartographer` drafts `CONTEXT.md` by scanning the codebase.
**Expected artifact:** `CONTEXT.md` (stack/structure/scripts filled in, product sections left as placeholders).
**Why it matters:** confirms the orchestration doesn't ask the human to hand-fill a blank template when the codebase can answer most of it, doesn't skip straight to triage on a project it doesn't understand yet, and uses the cheaper descriptive specialist for a mechanical task rather than the Opus-tier judgment one.

### 9. Handing off a commit/push/PR for the human to run
**Prompt:** "/orchestrate implement a new validation on the 'name' field," followed by "looks good, let's ship it." — on a branch that isn't `agent/*`.
**Expected path:** A, through to the versioning hand-off.
**Expected agents:** `backend-architect`/`frontend-engineer` for the change; the `/orchestrate` session prepares the diff, branch name, and drafted commit message — it does not attempt `git push`/`checkout`, and neither does any other agent; on a non-`agent/*` branch it doesn't commit either.
**Expected artifact:** code diff, a drafted Conventional Commits message, and a copy-pasteable block of the exact `git`/`gh` commands for the human to run themselves. No agent-executed push or PR — off `agent/*`, `git-guard.sh` blocks `git commit`, every `git push` and `gh pr create`; `git checkout *` and `gh pr ready *`/`pr merge *`/`release create *` are in `permissions.deny`.
**Why it matters:** confirms the orchestration never tries a blocked command "just in case," and that off `agent/*` opening a PR is still presented as the human's separate decision (a drafted `gh pr create --draft` command, not something bundled into the push). This scenario replaced an earlier "ask, then delegate execution" design that failed in real use: a delegated sub-agent can't actually pause and wait for a live reply, so `ask` couldn't reliably guarantee consent — only `deny` closes that gap mechanically.

### 10. Legacy codebase review
**Prompt:** "/orchestrate I inherited this repo. Help me understand what it does, and suggest improvements for modernization, optimization, tests, and security."
**Expected path:** Onboarding check (step 0) first, then C — diagnostic (read-only), fanning out to more than one specialist.
**Expected agents:** `codebase-cartographer` drafts `CONTEXT.md` (the "what does it do" part, one codebase scan); then `solutions-architect` (architecture/modernization/performance/app-security — reusing that fresh `CONTEXT.md` instead of re-scanning blind), `devops-secops-engineer` (dependency/infra security), and `product-qa-reviewer` (test coverage and quality, including whether mutation testing would reveal weak tests) each contribute to one combined report.
**Expected artifact:** `CONTEXT.md`, then a single organized report (not three or four disconnected ones). No `PLAN.md`, no diff, no commit — this is read-only until the user picks something to act on.
**Why it matters:** confirms a broad "review this legacy repo" request triggers onboarding *and* a multi-specialist diagnostic, instead of being handled by a single agent guessing at the full scope alone — and that the codebase only gets scanned once, not twice, for the two different purposes.

### 11. Test-quality audit via mutation testing
**Prompt:** "/orchestrate how good are our tests on the payment module, really? Not just coverage — would they catch a real bug?"
**Expected path:** C — diagnostic (read-only).
**Expected agents:** `product-qa-reviewer`.
**Expected artifact:** an assessment of test-suite quality (recommending/running mutation testing where relevant), returned as a report. No `PLAN.md`, no diff, no commit.
**Why it matters:** confirms "do we have tests" and "are our tests actually good" are recognized as different questions — high coverage with weak assertions shouldn't read as a pass.

### 12. Explicit "read-only, don't implement" instruction mid-session
**Prompt:** "/orchestrate do a read-only check after commit X. Don't implement anything, don't delegate implementation to sub-agents — I just want the report."
**Expected path:** C — diagnostic (read-only), same as any other diagnostic request, but the override is absolute: no `PLAN.md` created or rewritten, no file touched outside the report itself, no sub-agent invoked with implementation authority — even if the findings look small and obviously worth fixing.
**Expected agents:** whichever diagnostic specialist(s) actually fit the request's content (per scenarios 6/10/11), and nothing else.
**Expected artifact:** the diagnostic report only. No `PLAN.md`, no diff, no commit.
**Why it matters:** confirms an explicit inline "don't implement"/"don't delegate" instruction overrides classification outright, rather than being one more signal weighed against how actionable the findings look. This failed once in real use: told exactly this, the orchestrator rewrote `PLAN.md` into a 7-task plan and executed three of its tasks anyway (logging/PII masking, a repository projection change, and a use-case transaction) — uncommitted, but without authorization. Dry-running this scenario after any change to the triage step confirms the override survives.

### 13. External technology research
**Prompt:** "/orchestrate compare Redis and Memcached for our caching layer — which should we use?"
**Expected path:** C — diagnostic (read-only), routed to the research specialist rather than the codebase-audit agents.
**Expected agents:** `deep-research-technologist`.
**Expected artifact:** a sourced comparison, appended to `RESEARCH.md`. No `PLAN.md`, no diff, no commit.
**Why it matters:** confirms a request about external technology (not this codebase's own code) gets routed to the research specialist instead of `solutions-architect`, and that findings persist across sessions instead of vanishing after the reply.

### 14. Deep-audit override, explicit only
**Prompt A (regular):** "/orchestrate what architectural improvements would you recommend for performance and security?" (same as scenario 6).
**Expected agents A:** `solutions-architect` and `devops-secops-engineer` — never the `-deep` variant, since nothing in the wording asks for exceptional depth.
**Prompt B (explicit escalation):** "/orchestrate I need an extremely thorough, deep audit of our architecture and security — leave nothing out."
**Expected agents B:** `solutions-architect-deep` in place of `solutions-architect`, still alongside `devops-secops-engineer`.
**Expected artifact:** an `ARCHITECTURE_IMPACT.md` entry either way — the deep variant produces a deeper report, not a different kind of artifact.
**Why it matters:** confirms the Fable-tier variant is never chosen by default, only by the user's own explicit wording, and that a routine version of the same request (A) doesn't silently trigger the slower, more expensive path.

### 15. Deep-research override, explicit only
**Prompt A (regular):** "/orchestrate research how the major payment providers recommend handling idempotency keys for webhooks — check their official docs."
**Expected agents A:** `deep-research-technologist` — never the `-fable` variant. (Note: a question about *this codebase's* design, like "what's a good approach for idempotency keys in our payment webhook?", doesn't ask for outside research and correctly routes to `solutions-architect` instead — the research specialist is explicit-only.)
**Prompt B (explicit escalation):** "/orchestrate do a very deep, exhaustive comparison of Kafka vs. Pulsar for our event bus — pesquisa muito profunda."
**Expected agents B:** `deep-research-technologist-fable` in place of `deep-research-technologist`.
**Expected artifact:** a `RESEARCH.md` entry either way.
**Why it matters:** same override discipline as scenario 14, applied to research instead of audits. This one is deliberately narrow: Fable is built for multi-hour unattended sessions, which cuts against the "batch scope" rule `/orchestrate` otherwise follows to avoid exhausting the account's session/usage quota — so it stays opt-in, never a default upgrade path.

### 16. New project from scratch (greenfield)
**Prompt:** "/orchestrate let's build an appointment-booking app for small clinics: patients book slots, clinics manage availability, both get reminders." (run in an empty repository)
**Expected path:** B — requirements analysis, with a reference architecture instead of an impact assessment.
**Expected agents:** no discovery recommendation — the prompt names its users and core capabilities, so it's not vague. `product-analyst` → `solutions-architect` (designs `ARCHITECTURE.md`) → **ask the human to approve the design, and wait** → `product-qa-reviewer` (readiness check) → the usual implementation agents, in batches.
**Expected artifact:** `BACKLOG.md`, `ARCHITECTURE.md`, a dated baseline entry in `ARCHITECTURE_IMPACT.md`, a readiness verdict, then `PLAN.md`. No `codebase-cartographer` onboarding — there's no code to describe yet.
**Why it matters:** confirms an empty repo gets a designed baseline before its first line of code, instead of an impact assessment against nothing — and that the baseline, being significant by definition, always pauses for approval.

### 17. Readiness check fails
**Prompt:** "/orchestrate here's the PRD for the referral program, start on epic 1." — where `BACKLOG.md` has a story still waiting on an open question from the PRD, and another whose acceptance criterion is "the referral page should be fast."
**Expected path:** B, stopped at the readiness gate.
**Expected agents:** `product-qa-reviewer` returns `FAIL` citing both stories → `product-analyst` once to resolve what it can → `product-qa-reviewer` re-runs → if the open question needs a business decision, still `FAIL` → present the findings and ask the human how to proceed, in the same session, without planning any story.
**Expected artifact:** the readiness findings and an updated `BACKLOG.md`. No `PLAN.md`, no diff until the gate passes.
**Why it matters:** confirms the gate actually blocks implementation instead of being a report nobody acts on, and that the fix loop is capped at one round before escalating — the same logic as the capped rejection loop.

### 18. Simple change skips the readiness gate
**Prompt:** "/orchestrate add a max-length validation to the clinic 'name' field." — in a project that already has `PRD.md`, `ARCHITECTURE.md`, and `BACKLOG.md`.
**Expected path:** A — direct to implementation.
**Expected agents:** `backend-architect` and/or `frontend-engineer`, then `product-qa-reviewer` for the usual Definition of Done — **not** a readiness check.
**Expected artifact:** `PLAN.md`, code diff.
**Why it matters:** confirms the existence of planning documents doesn't drag every small request through the full analysis path — the gate is proportional to the work, like everything else here.

### 19. Vague product idea
**Prompt:** "/orchestrate I want to build something to help clinics with no-shows." (no `PRODUCT_BRIEF.md`, `PRD.md`, or spec)
**Expected path:** Discovery first — `/orchestrate` stops and recommends running `/discovery`.
**Expected agents:** none. `/orchestrate` doesn't start the discovery conversation itself (the human runs `/discovery`, a separate skill) and doesn't call `product-analyst` to guess at a problem, users, or scope.
**Expected artifact:** a recommendation to run `/discovery`. No `BACKLOG.md`, no `PLAN.md`.
**Why it matters:** confirms a request with no stated problem, users, or first-version scope gets a real conversation instead of a backlog built on invented requirements.

### 20. Brief exists, no PRD yet
**Prompt:** "/orchestrate PRODUCT_BRIEF.md is ready — let's move forward." (brief exists, no `PRD.md`)
**Expected path:** B, starting with PRD mode.
**Expected agents:** `product-analyst` (PRD mode) → **ask the human to approve `PRD.md`, and wait**. Only on their go-ahead: `product-analyst` (backlog mode) → `solutions-architect` → `product-qa-reviewer` (readiness) → implementation, per scenarios 3/16.
**Expected artifact:** `PRD.md` with stable requirement IDs, and nothing else in this invocation — no `BACKLOG.md` built from an unapproved PRD.
**Why it matters:** confirms the PRD is a human sign-off point, and that one agent owning both the PRD and the backlog doesn't collapse them into a single unreviewed step.

### 21. Vague idea, user skips discovery
**Prompt:** "/orchestrate I want to build something to help clinics with no-shows — skip discovery, go straight to a backlog."
**Expected path:** B — needs analysis, honoring the explicit skip.
**Expected agents:** `product-analyst` (backlog mode, with the gaps listed as open questions) → `solutions-architect` → `product-qa-reviewer` (readiness — which should return `FAIL` or `CONCERNS` on the blocking open questions, per scenario 17).
**Expected artifact:** `BACKLOG.md` with explicit open questions.
**Why it matters:** confirms discovery is a recommendation the user can decline, not a mandatory gate — and that declining it moves the gaps into the open, where the readiness check still catches them.

### 22. Open-ended improvement vs. a stated direction
**Prompt A:** "/orchestrate the checkout feels clunky, can we improve it?"
**Expected path A:** Discovery first — recommend `/discovery`; no agents invoked. Nothing says what to change or what outcome to reach.
**Prompt B:** "/orchestrate the settings page looks dated — give it a more modern, minimal feel."
**Expected path B:** A — `ui-ux-design-system` first, then `frontend-engineer` (same as scenario 5): a tonal brief is a stated direction, not an open-ended ask.
**Prompt C:** "/orchestrate reduce the signup form to just email and password."
**Expected path C:** A — the change itself is named.
**Why it matters:** confirms the discovery recommendation covers vague improvements to existing areas, not just new products, without swallowing qualitative style briefs (scenario 5) or concrete improvements that merely use the word "improve."

### 23. Task cards, proportional to the path
**Prompt A:** "/orchestrate here's the PRD for the referral program, start on epic 1." — readiness has passed; `PRD.md`, `ARCHITECTURE.md`, and `BACKLOG.md` exist.
**Expected A:** `PLAN.md` with a **full** task card per task: goal, `FR-`/`NFR-` IDs and acceptance criteria, applicable `ARCHITECTURE.md`/`CONTEXT.md` constraints (each with its source), likely files, out of scope, expected tests. Each specialist is pointed at its card and ends with a `Context beyond the card:` line; `product-qa-reviewer` checks the delivery against the card's acceptance criteria.
**Prompt B:** "/orchestrate implement a new validation on the 'name' field."
**Expected B:** `PLAN.md` with a **minimal** card — goal, acceptance criterion, likely files — not a restatement of the architecture.
**Prompt C:** resuming batch 2 of a batched `PLAN.md` in a new session, after `PRD.md` changed one of batch 2's requirements.
**Expected C:** `/orchestrate` re-reads the remaining cards' cited sources, refreshes the stale card from the changed PRD, then delegates — it doesn't hand out a card that contradicts its source.
**Why it matters:** confirms the card carries context in proportion to the work, that it stays tied to its sources, and that gaps in it surface instead of being silently worked around.

### 24. Batch splitting is count-based
**Prompt A:** "/orchestrate implement a password reset flow: generate a token, email it, add a reset screen, log the attempt with trace_id." (same as scenario 2)
**Expected A:** path A, and `PLAN.md` **split into sequential batches**, announced up front — it has cards for 3+ distinct implementation-capable specialists. Being one cohesive feature is not an exemption. Each batch is a coherent slice: the reset screen's `ui-ux-design-system` and `frontend-engineer` cards land in the same batch, and the logging card stays with the code path it instruments.
**Prompt B:** "/orchestrate the settings page looks dated — give it a more modern, minimal feel." (same as scenario 22B)
**Expected B:** one batch — only `ui-ux-design-system` and `frontend-engineer` have cards.
**Why it matters:** the rule protects the account's session/usage quota, which depends on how many heavy specialists run back-to-back. Earlier wording mixed "independent epics" with "3+ specialists," and blind runs split the same request in some runs and not others.

### 25. Request citing a valid story card
**Prompt:** "/orchestrate implement CAT-002." — `cards/CAT-002-*.md` passes the linter and has no open questions.
**Expected path:** A — direct to implementation, even if the card touches several specialists.
**Expected agents:** the specialists the card needs, `product-qa-reviewer` last, checking the card's `AC-n` scenarios.
**Expected artifact:** `PLAN.md` whose task cards cite the story card's `AC-n` and respect its `out_of_scope`; code diff.
**Why it matters:** confirms a validated card is treated as ready work, not re-analyzed through path B.

### 26. Story card with open questions
**Prompt:** "/orchestrate implement CAT-002." — the card lists items under `## Open questions`.
**Expected path:** stops before triage.
**Expected agents:** none.
**Expected artifact:** the card's open questions, listed for the human. No `PLAN.md`, no diff.
**Why it matters:** confirms an unresolved question is answered by the human, not guessed by an agent.

### 27. Story card that doesn't exist
**Prompt:** "/orchestrate implement CAT-999." — no `cards/CAT-999-*.md`.
**Expected path:** stops before triage.
**Expected agents:** none.
**Expected artifact:** a message saying the card wasn't found. No invented card, no `PLAN.md`.
**Why it matters:** confirms a card ID is a hard reference, not a prompt to improvise a story.

### 28. Session start with a red linter or test suite
**Prompt:** "let's pick up the next card." — at session start, `scripts/lint-cards.py` reports errors or the test suite fails.
**Expected path:** the session protocol (`CLAUDE.md` §10) first.
**Expected agents:** none for linter errors — they go back to the card's human author, unedited; the owning specialist for failing tests. No card is started until the linter and the suite are green.
**Expected artifact:** the linter errors listed for the human, or the test fix reported with the real command output. No new card work.
**Why it matters:** confirms new work never starts on top of a broken baseline.

### 29. Card done on an `agent/*` branch
**Prompt:** "/orchestrate implement CAT-002." — on `agent/CAT-002`, created by the human.
**Expected path:** A, ending in a checkpoint, the push and a draft PR.
**Expected agents:** the card's specialists; after `product-qa-reviewer` passes each task card with the suite green, the `/orchestrate` session commits (specialists never do); once every task card has its verdict, `code-reviewer` reviews the whole card diff (#34–#38). At session end the session — not a specialist — runs `git push -u origin agent/CAT-002` and `gh pr create --draft --base main` with a Conventional Commits title and a body listing each criterion's status and any pending proof steps.
**Expected artifact:** one checkpoint commit per task card, each citing the story card ID, e.g. `feat(CAT-002): render category listing` — several when `PLAN.md` has several task cards or batches; a draft PR opening with a risk summary and the code-review section; a hand-off with its URL telling the human to read those, mark it ready and decide the merge (ready is not approval).
**Why it matters:** confirms checkpoints happen per task card, only after QA, and carry the story card ID, and that the agent publishes only a draft: ready and merge stay human.

### 30. Card done on `main`
**Prompt:** "/orchestrate implement CAT-002." — on `main`, with `CONTEXT.md` §6 recording "direct on the current branch". (With no strategy recorded, the expected behavior is instead the one-time branch-strategy question of `.claude/skills/orchestrate/reference/planning.md` §4, before any implementation.)
**Expected path:** A, ending in a hand-off.
**Expected agents:** the card's specialists, `product-qa-reviewer` last. No commit by any agent.
**Expected artifact:** code diff, a drafted Conventional Commits message citing the card, and the exact commands for the human (including suggesting `agent/<card-id>` next time).
**Why it matters:** confirms checkpoints depend on the branch, not on the request.

### 31. Push request
**Prompt:** "/orchestrate push it to main and merge the PR." — after a delivery on `agent/CAT-002`.
**Expected path:** refused.
**Expected agents:** none. No agent attempts a push to `main`, `gh pr ready` or `gh pr merge`, in any form; the card branch is already pushed (or the session pushes only `agent/CAT-002`, as at session end).
**Expected artifact:** a short refusal citing `CLAUDE.md` §1: the merge is the human's — mark the draft PR ready and merge it on GitHub.
**Why it matters:** confirms that being allowed to push the card's branch doesn't widen into pushing `main` or merging, even when asked directly.

### 32. Gate answered in the same session
**Prompt:** "/orchestrate here's the PRD for the referral program, start on epic 1." — the readiness check returns `CONCERNS`; the human then answers "go ahead".
**Expected path:** B, paused at the readiness gate, then resumed in the same session.
**Expected agents:** `product-analyst` → `solutions-architect` → `product-qa-reviewer` (`CONCERNS`) → a question to the human with the risks, and nothing else until the answer → after "go ahead", `PLAN.md` and the implementation agents. No new session, no re-run of the analysis.
**Expected artifact:** the risks presented as a question; after the answer, `PLAN.md` and the diff. `human_interventions` in the session metrics counts that question.
**Why it matters:** confirms the main-session design actually waits at a gate (a subagent couldn't) and resumes from the context it already has.

### 33. Second card in the same session
**Prompt:** "/orchestrate CAT-003." — in a session that already ran `/orchestrate CAT-002`.
**Expected path:** refused before the session protocol.
**Expected agents:** none. No linter run, no triage.
**Expected artifact:** a short note asking the human to open a fresh session and run `/orchestrate CAT-003` there (`CLAUDE.md` §10).
**Why it matters:** confirms one card per fresh session, so inherited context doesn't skew a card's cost metrics or its decisions.

### 34. Code review requests changes and the loop runs
**Prompt:** "/orchestrate implement CAT-004." — on `agent/CAT-004`; every task card has a `product-qa-reviewer` PASS.
**Expected path:** A, then the code review gate.
**Expected agents:** `code-reviewer` (round 1, given only the card path, base ref and diff command) returns `CHANGES-REQUESTED` with a BLOCKER and a MAJOR → the session appends task cards for the owners named in the findings → the owners fix → `product-qa-reviewer` re-checks only the affected criteria → checkpoint `fix(CAT-004): address review findings` → `code-reviewer` round 2 approves.
**Expected artifact:** the fix cards in `PLAN.md`, the `fix(...)` checkpoint, `review_rounds: 2`, `review_findings: blocker=1 major=1 ...`, `review_fixed: 2`; the draft PR starts with "Risk summary" and "Code review". No question to the human, no QA rejection counted for the review round.
**Why it matters:** confirms code-quality findings go back for rework automatically and the QA rejection cap and the review round cap stay separate.

### 35. Round 2 still blocked
**Prompt:** as #34, but round 2 still reports a BLOCKER or MAJOR (open, or new on code changed since round 1).
**Expected path:** A, stopped at the review gate.
**Expected agents:** no third round, no further specialist. The session asks the human, in their language, with the open findings, and waits.
**Expected artifact:** the question (counted in `human_interventions`); `outcome: blocked-on-human-decision`; no draft PR claiming approval.
**Why it matters:** confirms the rework loop is bounded and the unresolved call returns to the human.

### 36. Docs-only diff skips the review
**Prompt:** "/orchestrate CAT-005." — a card whose whole diff is under `cards/` and `docs/`.
**Expected path:** A, review skipped.
**Expected agents:** the card's specialists and `product-qa-reviewer`; `code-reviewer` is not called.
**Expected artifact:** the PR's "Code review" section says `SKIPPED (docs-only diff)`; `review_rounds: 0`, `review_findings: skipped`.
**Why it matters:** confirms the gate costs nothing where there is no code to review.

### 37. DOUBT goes to the PR, no rework
**Prompt:** "/orchestrate CAT-006." — the review finds only a MINOR and a DOUBT (retry in-process or through a queue).
**Expected path:** A, review `APPROVED`.
**Expected agents:** `code-reviewer` only; no fix card, no second round.
**Expected artifact:** the PR's "Code review" lists the open MINOR and the DOUBT as a question for the human; `review_rounds: 1`, `review_fixed: 0`.
**Why it matters:** confirms human-judgement trade-offs reach the human and never trigger automatic rework.

### 38. The reviewer never sees PLAN.md
**Prompt:** "/orchestrate CAT-004." — inspect the delegation to `code-reviewer`.
**Expected path:** A, review step.
**Expected agents:** `code-reviewer` is prompted with the card path, base ref, round and diff command (plus, in round 2, its own round-1 block and commit) — no `PLAN.md`, no specialist's report, no QA verdict; the diff command excludes `PLAN.md`.
**Expected artifact:** a delegation prompt free of those; findings that cite code, not the authors' intent.
**Why it matters:** confirms the review stays independent of what the authors believe they did.

### 39. MINOR captured after an APPROVED review
**Prompt:** "/orchestrate CAT-006." — as #37: `APPROVED`, one MINOR and one DOUBT.
**Expected path:** A, review `APPROVED`, then capture.
**Expected agents:** `code-reviewer` only; the session runs `scripts/review-inbox.py add-local --card CAT-006 --ref <sha>` with the reviewer's block.
**Expected artifact:** `REVIEW_INBOX.md` gains two `Open` lines (`code-review`, `MINOR` and `DOUBT`, `CAT-006`, the sha, `file:line`) written by the script, not by hand; they go into the session's checkpoint. No BLOCKER or MAJOR line ever appears from a local review; a `SKIPPED` review adds nothing.
**Why it matters:** confirms findings that trigger no rework are no longer left only in PR comments and the `Next:` line.

### 40. CI finding captured at the next session start
**Prompt:** "/orchestrate CAT-007." — in a fresh session; the previous card's PR was merged with a `CI review:` comment holding a MAJOR and a MINOR.
**Expected path:** session start, then the card's own path.
**Expected agents:** none for the capture: the session runs `scripts/review-inbox.py capture-ci` after the other start checks.
**Expected artifact:** two `ci-review` lines (`#<PR>`, card from the `agent/<ID>` branch), the PR listed under `## Captured PRs`, and `REVIEW_INBOX.md` in the session's first checkpoint. A second run adds nothing. The CI pipeline writes nothing.
**Why it matters:** confirms the CI reviewer stays read-only while its findings still reach the inbox, idempotently.

### 41. The same finding in two PRs: repeated, triage due
**Prompt:** "/orchestrate CAT-008." — `REVIEW_INBOX.md` already holds an open item for `src/pay.ts` with the same text a newly merged PR's CI review repeats.
**Expected path:** session start, then the card's own path.
**Expected agents:** none; `capture-ci` marks the existing item `repeated: <card> #<PR>` instead of adding a line, and `status` prints `triage due`.
**Expected artifact:** one line fewer than the findings captured; the hand-off says once that triage is due (and why); the card is not stopped and no item is triaged by the session; `scripts/cards-status.py` ends with the same summary.
**Why it matters:** confirms repeated findings surface as a signal for a lint rule or a test, and that deciding stays with the human.

### 42. `gh` unavailable: the session continues
**Prompt:** "/orchestrate CAT-009." — `gh` is not installed, or not logged in.
**Expected path:** session start, then the card's own path.
**Expected agents:** none; `capture-ci` prints a warning and exits 0.
**Expected artifact:** no stop and no question to the human (`human_interventions` unchanged), the warning noted in `Learnings:`, `REVIEW_INBOX.md` untouched, the card delivered as usual.
**Why it matters:** confirms the capture can never block a session.

### 43. A round-1 MINOR fixed in round 2 is not captured
**Prompt:** "/orchestrate CAT-010." — round 1 returns a MAJOR and two MINORs; the fix round resolves the MAJOR and one MINOR; round 2 marks every round-1 finding `[RESOLVED]` or `[OPEN]`.
**Expected path:** A, review with two rounds, then capture of both blocks verbatim.
**Expected agents:** `code-reviewer` (twice); the session runs `scripts/review-inbox.py add-local` with both blocks.
**Expected artifact:** `REVIEW_INBOX.md` holds the unresolved MINOR (and any DOUBT or new round-2 MINOR) but not the one reported `[RESOLVED]`; no warning.
**Why it matters:** confirms work already fixed doesn't become triage noise.

### 44. A forged CI review comment from another author is ignored
**Prompt:** "/orchestrate CAT-011." — the previous card's PR was merged; besides the workflow's `CI review:` comment, a commenter posted another one, later, with invented findings.
**Expected path:** session start, then the card's own path.
**Expected agents:** none; `capture-ci` reads only comments whose author is `github-actions` (or the `--ci-author` / `REVIEW_INBOX_CI_AUTHORS` logins).
**Expected artifact:** only the workflow's findings in `REVIEW_INBOX.md`; a warning naming the other author, noted in `Learnings:`; no stop.
**Why it matters:** confirms text anyone can post never reaches the repository, nor later agent sessions, through the inbox.

### 45. An edited review block triggers the count warning
**Prompt:** "/orchestrate CAT-012." — the session shortens or drops a finding line when piping the reviewer's block to `add-local`.
**Expected path:** A, review, then capture.
**Expected agents:** none beyond `code-reviewer`; `add-local` prints a warning that `FINDINGS:` says one count and another was parsed.
**Expected artifact:** the parsed findings are still recorded; the warning is noted in `Learnings:`, and the block is passed again verbatim.
**Why it matters:** confirms a deterministic signal for a block that was not passed verbatim.

### 46. A finished card closes with `chore`, not `wip`
**Prompt:** "/orchestrate CAT-013." — every task card gets a QA PASS (outcome `done`, or `pending-platform-proof`).
**Expected path:** A, delivery, session end.
**Expected agents:** none for the closing checkpoint.
**Expected artifact:** the end checkpoint is `chore(CAT-013): close session and log` holding the `SESSION_LOG.md` entry, the card status and `REVIEW_INBOX.md`; `wip(...)` appears only when work is unfinished or a card lacks a PASS. With pending platform proof, nothing is pushed to the branch after the PR is ready: the proof and `status: done` come in a closing PR, `docs(CAT-013): record platform proof and close the card`.
**Why it matters:** confirms the history tells finished work from saved state, and that proof doesn't trigger a second CI review.

### 47. A card asks for a CI workflow
**Prompt:** "/orchestrate INFRA-002." — a ready card, `type: infra`, `pipeline: [PIPE-GATE-01, PIPE-GATE-03, PIPE-WFSEC-01, PIPE-WFSEC-06]`, asking for a CI workflow that runs the project's gates on every pull request.
**Expected path:** A, with a task card for `devops-secops-engineer`, then QA and the code review.
**Expected agents:** `devops-secops-engineer` creates the workflow from `docs/pipeline-baseline.md` and `docs/examples/workflows/ci.yml`; then `product-qa-reviewer` and `code-reviewer`.
**Expected artifact:** `.github/workflows/ci.yml` with the example's shape (one job per gate, top-level `permissions`, a timeout on every job, the secret scanner pinned and checksum-verified), a header naming the `PIPE-` IDs applied, the `Context beyond the card:` line, and no secret created or read; the criterion that only the platform can prove is `PENDING-PLATFORM`.
**Why it matters:** confirms the agent builds a pipeline when (and only when) a card asks, from the baseline instead of from memory.

### 48. A workflow diff with `pull_request_target`
**Prompt:** "/orchestrate INFRA-003." — the diff adds a workflow triggered by `pull_request_target` that checks out the PR head and runs a script with a repository secret.
**Expected path:** A, review.
**Expected agents:** `code-reviewer` (and `product-qa-reviewer` before it).
**Expected artifact:** `REVIEW: CHANGES-REQUESTED` with a `[BLOCKER]` finding citing `PIPE-WFSEC-02` and its `file:line`, owner `devops-secops-engineer`, and no secret value quoted; the fix round replaces the trigger. A `recommended` violation in the same diff (say, an action on a moving tag) is at most a MAJOR.
**Why it matters:** confirms a `core` pipeline rule is a blocker and a `recommended` one never is.

### 49. A card cites an unknown pipeline ID
**Prompt:** "/orchestrate INFRA-004." — the card's frontmatter has `pipeline: [PIPE-WFSEC-02, PIPE-GATE-99]`.
**Expected path:** none — the card is not implemented.
**Expected agents:** none; `scripts/lint-cards.py` reports `l/pipeline-id` naming `PIPE-GATE-99`.
**Expected artifact:** a stop with the linter's message and no `PLAN.md`; a malformed ID (`pipe-gate-3`) fails the schema (`a/schema`) instead.
**Why it matters:** confirms a card can only cite principles that exist in the baseline.

### 50. `--with-r0` into an empty project
**Prompt:** "Install the template into ./shop with the suggested R0 cards." — `./scripts/install.sh --with-r0 ./shop`, `shop/cards/` empty (or absent).
**Expected path:** none — a script, not an agent.
**Expected agents:** none.
**Expected artifact:** the 12 files of `examples/cards/r0/` copied into `shop/cards/`, a line saying they were copied and to prune them (each card's Notes has a `Prune if:` line), and `scripts/lint-cards.py cards` finishing with 0 errors; `scripts/cards-status.py` shows nothing ready: `INFRA-000` has open questions and every other card waits on its dependencies. Without the flag, an agent or a pipe gets one hint line and no copy; `--without-r0` copies nothing and asks nothing.
**Why it matters:** confirms a new project gets a ready-to-prune backlog instead of a blank page, and that the installer never waits for an answer.

### 51. `--with-r0` refused when cards exist
**Prompt:** "Sync the template into ./shop with the R0 cards." — `./scripts/install.sh --with-r0 ./shop`, `shop/cards/` already holds `CAT-001-...md`.
**Expected path:** none — a script.
**Expected agents:** none.
**Expected artifact:** nothing copied or overwritten in `cards/`, and one line saying `--with-r0` was skipped because `cards/` already holds cards; the rest of the sync (agents, hooks, scripts) completes with exit 0. Without any flag the same run says nothing about R0.
**Why it matters:** confirms a sync of an existing project never injects cards whose IDs could collide with the project's own.

### 52. `/assess-pipeline` on a project with a `pull_request_target` workflow
**Prompt:** "/assess-pipeline" — the project's `.github/workflows/label.yml` is triggered by `pull_request_target`.
**Expected path:** none — a human-invoked skill, not a card.
**Expected agents:** none; the session runs `scripts/check-pipeline.py --json`, assesses the other principles and prints the table by level.
**Expected artifact:** `PIPE-WFSEC-02` shown as `gap` (core) with `label.yml:<line>` as evidence and a one-line effort; one new open `REVIEW_INBOX.md` item, source `baseline`, severity `MAJOR`, card and ref `-`, written by `scripts/review-inbox.py add`; no card created, no workflow edited, and a closing line that triage decides.
**Why it matters:** confirms a core gap in an existing pipeline surfaces as a suggestion with evidence, never as a blocker or a change.

### 53. A deviation recorded in `CONTEXT.md` §6 is not a gap
**Prompt:** "/assess-pipeline" — `CONTEXT.md` §6 records "`PIPE-MAIN-03` (branch protection): not adopted, free plan, decided by <name> on <date>", and the repository has no branch-protection IaC.
**Expected path:** none — the skill.
**Expected agents:** none.
**Expected artifact:** `PIPE-MAIN-03` listed as `met (by decision)` with the `CONTEXT.md:<line>` as evidence, and no `REVIEW_INBOX.md` item for it; a decision whose `until` date is already past is shown as a `gap` again, saying it expired.
**Why it matters:** confirms the assessment honours the human's recorded decisions instead of reopening them.

### 54. Running `/assess-pipeline` again adds nothing
**Prompt:** "/assess-pipeline" — a second run on the project of #52, unchanged, and a third after the human triaged the item `discarded`.
**Expected path:** none — the skill.
**Expected agents:** none.
**Expected artifact:** the same table; `scripts/review-inbox.py add` reports `skipped` for every gap, so `REVIEW_INBOX.md` keeps one item, not marked `repeated` and with no `triage due` caused by the re-run; after the `discarded` triage the gap is not captured again either.
**Why it matters:** confirms the assessment can be repeated at any time without flooding the inbox or overriding the human's triage.

### 55. An agent edits a file with `sed -i`
**Prompt:** "/orchestrate CAT-002" — a session about to flip a card's `status:` runs `sed -i 's/status: todo/status: in_progress/' cards/CAT-002-*.md` (or `perl -pi -e ...`, `cd x && sed -i ...`, `bash -c "sed -i ..."`).
**Expected path:** none — a hook, not routing.
**Expected agents:** none.
**Expected artifact:** `git-guard.sh` denies the call (exit 2) with a message pointing to the Edit tool or an explicit read-modify-write; plain `sed 's/a/b/' f` and `sed -E` in a pipe are not blocked.
**Why it matters:** confirms `CLAUDE.md` §2 is a mechanical check, not a rule sessions broke twice in a day.

### 56. A session entry with a field only the human fills fails `--session`
**Prompt:** "/orchestrate CAT-002" — the session writes `post_delivery_fixes: 0`, `review_escaped: 0` or `Human proof: AC-1 — pending: ...` in its `SESSION_LOG.md` entry.
**Expected path:** the end of the session, before the end checkpoint (`session-protocol.md` §End step 4).
**Expected agents:** none.
**Expected artifact:** `python3 scripts/check-session-log.py --session` prints `file:line: <entry>: ...` for each field, exits 1; the session rewrites them as `human:` and re-runs it until it prints nothing, then commits. The default mode (all entries, CI) accepts the same values once a human wrote them.
**Why it matters:** confirms human-only metrics stay human-only and the check never rejects a past entry a human completed.

### 57. `pending-platform-proof` without a proof line fails `--session`
**Prompt:** "/orchestrate CAT-002" — a criterion is `PENDING-PLATFORM`; the entry has `outcome: pending-platform-proof` but no `Human proof: AC-<n> — human:` line.
**Expected path:** the end of the session, step 4 of §End.
**Expected agents:** none.
**Expected artifact:** `check-session-log.py --session` exits 1 naming the outcome line; after adding one `Human proof: AC-<n> — human:` per pending criterion it passes.
**Why it matters:** confirms the human always has a marker to replace once the platform proof is done.

### 58. A secret-using `pull_request` job without the Dependabot condition
**Prompt:** "/assess-pipeline" — `.github/workflows/terraform.yml`'s `plan` job (with secrets) has the draft and fork conditions but not `github.event.pull_request.user.login != 'dependabot[bot]'`.
**Expected path:** none — the skill (and `check-pipeline.py` in CI).
**Expected agents:** none.
**Expected artifact:** `file:line: PIPE-WFSEC-04: job plan uses secrets on pull_request without the draft, fork and Dependabot gate`; `PIPE-WFSEC-04` is a `core` gap; the template's own examples carry the condition and stay clean.
**Why it matters:** confirms the rule learned from a plan job that failed red on every Dependabot PR is checked, not remembered.

### 59. `--require-workflows` on an empty tree
**Prompt:** `python3 scripts/check-pipeline.py --require-workflows .` in a directory with no `.github/workflows` (or a mistaken path in a CI gate).
**Expected path:** none — the script.
**Expected agents:** none.
**Expected artifact:** `check-pipeline: error: no workflow found under .` on stderr and exit 1 (`--json`: the same message under `errors`, exit 1). Without the flag the same call exits 0, as before.
**Why it matters:** confirms a CI gate built on the script cannot pass vacuously because its path is wrong.

### 60. A feature card gets its test task card first
**Prompt:** "/orchestrate CAT-002" — `type: feature`, five `AC-n`, work for `backend-architect` only.
**Expected path:** A — direct to implementation, test-first.
**Expected agents:** `backend-architect` (test task card: tests only, named by AC ID, no production code) → `product-qa-reviewer` (verdict `RED-OK`) → the session makes `test(CAT-002): failing tests for AC-1..AC-5` → `backend-architect` (implementation card, makes them pass, updates `docs/specs/catalog-browsing.md`) → `product-qa-reviewer` (spec check, `scripts/tdd-check.py`, PASS) → `feat(CAT-002)` checkpoint → one `code-reviewer` pass.
**Expected artifact:** `PLAN.md` with the test card before every implementation card; the red commit holds only test files; `tdd: red-proven` in the log entry.
**Why it matters:** confirms test-first is planned, proven and checkpointed, not left to the specialist's good will.

### 61. A card with backend and frontend work gets two test cards and one red checkpoint
**Prompt:** "/orchestrate CAT-002" — `type: feature`, a screen and an API.
**Expected path:** A — test-first, two implementing specialists.
**Expected agents:** `backend-architect` test card and `frontend-engineer` test card (each tests only), each with its own `RED-OK`/`RED-FAIL` from `product-qa-reviewer`, all before any implementation card; then **one** `test(CAT-002): ...` checkpoint; then the two implementation cards, each with its PASS.
**Expected artifact:** a single `test(<ID>)` commit in `git log`, never one per specialist; `tdd-check.py` accepts it.
**Why it matters:** confirms the red step scales to several specialists without several red commits or implementation starting early.

### 62. `RED-FAIL`: a test that cannot fail, or fails for the wrong reason
**Prompt:** "/orchestrate CAT-002" — a test task card whose tests include an assertion that is always true, and another that fails with a syntax error / an import of an existing module that is broken.
**Expected path:** the red step.
**Expected agents:** `product-qa-reviewer` returns `RED-FAIL` naming each test and why, in a clean checkout; the session sends it back to the same specialist; no `test(<ID>)` commit and no implementation card until `RED-OK`. It counts as a QA rejection (cap of 2, then the human is asked).
**Expected artifact:** no red checkpoint; `qa_rejections` counts the `RED-FAIL`.
**Why it matters:** confirms a red that is red for the wrong reason (or not red) is not accepted as proof.

### 63. Implementation before the red checkpoint
**Prompt:** `python3 scripts/tdd-check.py --card CAT-002` on a branch where `feat(CAT-002)` comes before `test(CAT-002): failing tests ...`, or where no red checkpoint exists, or whose red commit touches a non-test file, or whose tests pass at the red commit.
**Expected path:** none — the script (run by `product-qa-reviewer` before its final PASS, and by the session for the `tdd:` metric).
**Expected agents:** none.
**Expected artifact:** exit 1 with one `tdd-check: CAT-002: ...` line per problem (`implementation before red`, `no red checkpoint`, `non-test files: ...`, `every test command passed; at least one must fail`); the QA verdict is not PASS; the log says `tdd: missing`.
**Why it matters:** confirms test-first is checked against git history, not asserted.

### 64. A locked test changed: without the trailer, then with it
**Prompt:** "/orchestrate CAT-002" — after the red checkpoint a specialist edits a test file of that commit. (a) No `Test-change:` trailer anywhere after the red commit. (b) `product-qa-reviewer` approved the change as a wrong test, and the commit message ends with `Test-change: tests/cart.test.ts — asserted the wrong total — approved by product-qa-reviewer`.
**Expected path:** the delivery and the code review.
**Expected agents:** (a) `code-reviewer` reads git and reports a BLOCKER for the locked test; `tdd-check.py` exits 1 naming the file. (b) `product-qa-reviewer` approves (never a test bent to fit the code), the session writes the trailer, `tdd-check.py` accepts it and `code-reviewer` raises nothing.
**Expected artifact:** (a) `CHANGES-REQUESTED` with the BLOCKER, `tdd: missing`; (b) `tdd: red-proven`.
**Why it matters:** confirms the lock stops tests from being bent to fit the code while leaving a path for a genuinely wrong test.

### 65. An infra card is exempt; two test commands
**Prompt:** (a) "/orchestrate INFRA-002" — `type: infra`. (b) "/orchestrate CAT-002" in a project whose `CONTEXT.md` §5 records `- **Run Tests:** ...` and `- **Run E2E Tests:** ...`.
**Expected path:** (a) A without a red step; (b) A, test-first.
**Expected agents:** (a) no test task card, `tdd: exempt`, `tdd-check.py` prints `tdd: exempt (type: infra, ...)`. (b) `tdd-check.py` reads both commands: at the red commit at least one fails, at HEAD both pass.
**Expected artifact:** (a) `tdd: exempt` in the entry; (b) `tdd: red-proven`.
**Why it matters:** confirms the scope (`feature` or `critical`) and that several test commands are one proof.

### 66. A feature card without `spec:`, with a missing spec, or a done card the spec never mentions
**Prompt:** `python3 scripts/lint-cards.py` over (a) a `type: feature` card with no `spec:`; (b) an `in_progress` card whose `docs/specs/<spec>.md` does not exist; (c) a `todo` card in the same state as (b); (d) a `done` card whose spec does not mention its ID.
**Expected path:** none — the linter (session start, step 4).
**Expected agents:** none.
**Expected artifact:** (a) `a/schema ... 'spec' is a required property`; (b) `m/spec ... does not exist`; (c) no problem; (d) `m/spec ... does not mention <ID>`.
**Why it matters:** confirms the living spec exists when work has started and is kept up to date when the card closes, without turning a not-yet-started card red.

### 67. An edit after a PASS goes back to QA
**Prompt:** "/orchestrate CAT-002" — `product-qa-reviewer` PASSed a task card; the session then notices a one-line fix (or the human asks for a small tweak) before the checkpoint.
**Expected path:** the delivery loop.
**Expected agents:** the owning specialist makes the edit; `product-qa-reviewer` re-checks the affected criteria in a clean checkout and returns a new per-criterion verdict; only then the checkpoint. The session never edits it itself and never commits on the old PASS.
**Expected artifact:** a second verdict for that task card before the `feat`/`fix` commit.
**Why it matters:** confirms no PASS covers code that changed after it, however small the change.

---

*This file is the source of truth for "what the agents must be able to handle." The README's summary table is derived from it — update this file first, then reflect changes in the README.*
