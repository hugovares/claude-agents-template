# Session protocol (resume without memory)

## One card per fresh session
Each `/orchestrate` run works on **one story card (or one request) in a fresh Claude Code session** (`CLAUDE.md` §10). Inherited context skews both the cost metrics and the decisions. If this session already worked on another card or request — earlier turns, a previous `/orchestrate` run — don't start: tell the human to open a new session and run `/orchestrate <card-id>` there. Resuming the same card in a new session is fine; that's what `SESSION_LOG.md` is for.
Card work runs on `agent/<card-id>`: `card-branch-guard.sh` (UserPromptSubmit) blocks `/orchestrate <card-id>` on any other branch before this skill loads, and shows the human the git commands to create it. On that branch the same hook also refuses a card that is missing, `done`/`blocked`, has open questions or unfinished dependencies, or whose last `SESSION_LOG.md` entry is `blocked-*` with no later commit on the card (scripts/card_readiness.py). After a code-review stop (`delivery.md` §Code review step 5) the human answers with a checked `- [x] Review finding <file:line>: <decision> — <why>` under the card's `## Open questions` and commits it. The checks below still run: the hook is a convenience for the human, it fails open when it cannot run.

## Timestamps
Get every time from `date`, never from an estimate. Local time with its UTC offset:

```bash
date '+%Y-%m-%d %H:%M %z' | sed -E 's/([0-9]{2})$/:\1/'   # → 2026-12-21 14:05 -03:00
```

## Start
1. Record the start time (above) for `session_total`.
2. Read the last entry of `SESSION_LOG.md` (missing → first session: create it from `SESSION_LOG.md.template`).
3. Check the local tools: run each check command in `CONTEXT.md` §5 "Required local tools" (a `CONTEXT.md` without that table: only the card's tools), and `command -v <tool>` for each command-line tool the card names that the table doesn't list. If any is missing or its check exits non-zero, ask the human — which tool, the command and its output — and wait (counts toward `human_interventions`). Never install, upgrade, or substitute a tool yourself, and never ask a specialist to.
4. Run `scripts/lint-cards.py`, `scripts/cards-status.py`, and the project's test suite (command in `CONTEXT.md`).
5. If the linter or the tests fail, fixing that is the session's first job, before any card: linter errors go back to the card's human author (cards are their input contract, don't rewrite them), failing tests to the owning specialist.
6. Run `python3 scripts/review-inbox.py capture-ci`, then `python3 scripts/review-inbox.py status` (both only when `scripts/review-inbox.py` exists). `capture-ci` reads the CI review of merged PRs not captured yet and writes `REVIEW_INBOX.md`; the file goes into the session's first checkpoint (it never needs a checkpoint of its own). If `gh` is missing or not logged in it prints a warning and exits 0: note it in `Learnings:` and go on, never stop for it. If `status` prints `triage due`, mention it once in the hand-off (the human triages, `docs/story-card-contract.md` §9.1); never stop the card for it, and never triage an item yourself.

## End
1. Update `status:` in the frontmatter of every card touched — `in_progress`, not `done`, while any criterion is `PENDING-PLATFORM` (`delivery.md` §Platform proof).
2. Append an entry to `SESSION_LOG.md` in the format of its header. The heading uses the end time from `date`: `## YYYY-MM-DD HH:MM -03:00 — <card id or topic>` (your offset).
3. Run `python3 scripts/session-tokens.py --log` (plus `--design <name>` only when the human's prompt set one) and end the entry with the `Metrics:` block filled per `delivery.md` §Metrics: the script's `design`, `agents` and `session_total` lines as printed, plus `duration=` (`session_total`: end time minus start time).
4. Run `python3 scripts/check-session-log.py --session` on the entry just written. It must print nothing: the human-only fields (`post_delivery_fixes`, `review_escaped`, every `Human proof:` value) are exactly `human:`, a `pending-platform-proof` outcome has a `Human proof: AC-<n> — human:` line per pending criterion, and the `Metrics:` block has every field of the template. Fix the entry and run it again until it passes; never fill a human field (not even with `0`) to satisfy it, and never write a marker such as `pending:` in place of `human:`. Without `scripts/check-session-log.py` in the project, check the same points by hand.
5. The code review (`delivery.md` §Code review) runs before this step, once every task card has a QA verdict; a session that stops earlier has none, and says so in `Blocked:`/`In progress:`. On `agent/*` with work uncommitted, make the end checkpoint (`delivery.md` §Checkpoints) so it holds the status changes, the entry and any `REVIEW_INBOX.md` change (start capture, review capture) too: `wip(<ID>): ...` when work is unfinished or a task card lacks a PASS; `chore(<ID>): close session and log` when every task card has a PASS (outcome `done` or `pending-platform-proof`).
6. On `agent/*`, if the branch has checkpoints not yet on `origin` (`git log origin/<branch>..HEAD`, or the branch was never pushed): push it and open its draft PR (`delivery.md` §Push and draft PR). Then the hand-off (`delivery.md` §Hand-off).
