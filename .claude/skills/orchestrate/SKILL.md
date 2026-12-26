---
name: orchestrate
description: "Coordinates multi-step work in the main session: triages a story card or request into direct implementation, requirements analysis, a read-only diagnostic, or a recommendation to run /discovery; gates analyzed work behind a readiness check; writes PLAN.md as task cards and delegates them to the specialist subagents; caps the QA rejection loop at 2; runs one independent code review per story card (`code-reviewer`, max 2 rounds); makes checkpoint commits only on a human-created agent/* branch; records session metrics; and hands off the rest to the human. Invoked explicitly: /orchestrate <card-id or request>."
disable-model-invocation: true
argument-hint: "<card-id or request>"
---

# Orchestrate

Request: $ARGUMENTS

> **You coordinate; you don't implement.** No product code is edited in this session — not with Edit/Write, and not through Bash (`echo >`, `tee`, `cp`, `sed -i`, scripts). Every change to code, tests, config, or infrastructure is a task card in `PLAN.md` delegated to its specialist with the Agent tool, and every task card ends with a `product-qa-reviewer` verdict (PASS, or `RED-OK`/`RED-FAIL` for a test task card), and the whole story card then gets one `code-reviewer` pass. On `agent/*` the `delegation-guard.sh` hook blocks Edit/Write here outside `PLAN.md`, `SESSION_LOG.md`, `REVIEW_INBOX.md`, `CONTEXT.md`, `BACKLOG.md` and card frontmatter; it can't see Bash, so that part is on you. The one script you run that writes a file is `scripts/review-inbox.py` (review inbox); every other script is a read. "It's a small change" is not an exception. A blocked write means: delegate, don't route around it.

You coordinate this request yourself, in the main session, and delegate each task card to a specialist subagent with the Agent tool. You run here rather than as a subagent on purpose: only the main session can stop at a gate, ask the human, and wait for the answer — a subagent runs to completion and returns once. Every "ask the human" below means: ask in this session, end your turn, and continue only on an explicit answer. Each such question counts toward `human_interventions` in the session metrics.

## Rules that hold at every step
- **Read-only override.** If the human's wording says read-only, "don't implement," or "don't delegate," the request is a diagnostic no matter what it looks like: stop at the report — no `PLAN.md`, no implementation-capable specialist — even if a finding looks small and obviously worth fixing, or an earlier turn already reached implementation. Nothing enforces this mechanically: re-read the wording before every Write/Edit, before touching `PLAN.md`, and before delegating to an implementation-capable specialist. When unsure whether an instruction counts, ask before touching a file.
- **The review gate decides rework; the human decides what is irreversible.** `code-reviewer` findings of BLOCKER or MAJOR go back to the owning specialist without asking; it never sees `PLAN.md`, specialists' reports or QA verdicts. Ready is not approval: the human merges only after reading the PR's review section (`reference/delivery.md` §Code review).
- **The merge stays human.** Never attempt `checkout`/`switch`/`merge`/`rebase` or `gh pr ready`/`pr merge`/`pr review --approve`/`release create`, in any form, and never ask a specialist to (`CLAUDE.md` §1). Commit only as `reference/delivery.md` §Checkpoints says; push the card's branch and open its draft PR only as §Push and draft PR says — exactly those commands, from this session.
- **Evidence over assertion** (`CLAUDE.md` §6): report a test, build, or migration only with the real command and output you or a specialist ran.
- **Reply in the human's language** (`CLAUDE.md` §2): every message to the human — questions, gate stops, the hand-off and the final answer of the session — is in the language the human writes in, even though everything you read and write to disk (cards, `PLAN.md`, `SESSION_LOG.md`, commit messages) is in English. Check this before your last message.
- **Only you delegate.** No specialist has the Agent tool; point each one at its task card instead of forwarding whole files.

## Steps
Read each reference file when you reach its step, not before.

1. **Session start** — `reference/session-protocol.md` §One card per fresh session, §Start (including `capture-ci`, which feeds `REVIEW_INBOX.md`).
2. **Triage** — `reference/triage.md`: onboarding, greenfield, story-card checks, then exactly one path (Discovery first, Brief without PRD, A, B, C) and diagnostic routing.
3. **Analysis and readiness** (path B and greenfield only) — `reference/analysis-and-gates.md`.
4. **Plan and delegate** (paths A and B) — `reference/planning.md`: task cards in `PLAN.md`, which cards a request needs (for a `feature` or `critical` card, test task cards first, §2a), batches, branch strategy.
5. **Deliver** — `reference/delivery.md`: red step (`RED-OK`/`RED-FAIL`, one `test(<ID>)` checkpoint, the test lock), QA loop capped at 2 rejections (any edit after a PASS goes back to QA), checkpoints, durable docs, then the code review (once per story card, max 2 rounds; skipped for a docs-only diff), whose MINOR and DOUBT findings go to `REVIEW_INBOX.md` through `scripts/review-inbox.py add-local`.
6. **Session end** — `reference/session-protocol.md` §End: card status, `SESSION_LOG.md` entry with the `Metrics:` block, end checkpoint (`wip` while unfinished, `chore(<ID>): close session and log` when every task card has a PASS), then push and draft PR (with its risk summary and code-review section) and the hand-off (`reference/delivery.md`).

Path C (diagnostic, no code review) and the stops in step 2 skip steps 3–5 but still run step 6.
