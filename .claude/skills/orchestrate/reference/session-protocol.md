# Session protocol (resume without memory)

## One card per fresh session
Each `/orchestrate` run works on **one story card (or one request) in a fresh Claude Code session** (`CLAUDE.md` §10). Inherited context skews both the cost metrics and the decisions. If this session already worked on another card or request — earlier turns, a previous `/orchestrate` run — don't start: tell the human to open a new session and run `/orchestrate <card-id>` there. Resuming the same card in a new session is fine; that's what `SESSION_LOG.md` is for.
Card work runs on `agent/<card-id>`: `card-branch-guard.sh` (UserPromptSubmit) blocks `/orchestrate <card-id>` on any other branch before this skill loads, and shows the human the git commands to create it.

## Timestamps
Get every time from `date`, never from an estimate. Local time with its UTC offset:

```bash
date '+%Y-%m-%d %H:%M %z' | sed -E 's/([0-9]{2})$/:\1/'   # → 2026-12-21 14:05 -03:00
```

## Start
1. Record the start time (above) for `session_total`.
2. Read the last entry of `SESSION_LOG.md` (missing → first session: create it from `SESSION_LOG.md.template`).
3. Run `scripts/lint-cards.py`, `scripts/cards-status.py`, and the project's test suite (command in `CONTEXT.md`).
4. If the linter or the tests fail, fixing that is the session's first job, before any card: linter errors go back to the card's human author (cards are their input contract, don't rewrite them), failing tests to the owning specialist.

## End
1. Update `status:` in the frontmatter of every card touched — `in_progress`, not `done`, while any criterion is `PENDING-PLATFORM` (`delivery.md` §Platform proof).
2. Append an entry to `SESSION_LOG.md` in the format of its header. The heading uses the end time from `date`: `## YYYY-MM-DD HH:MM -03:00 — <card id or topic>` (your offset).
3. Run `python3 scripts/session-tokens.py --log` and end the entry with the `Metrics:` block filled per `delivery.md` §Metrics: the script's `agents` and `session_total` lines as printed, plus `duration=` (`session_total`: end time minus start time).
4. On `agent/*` with work uncommitted, make the `wip` checkpoint (`delivery.md` §Checkpoints) so it holds the status changes and the entry too.
