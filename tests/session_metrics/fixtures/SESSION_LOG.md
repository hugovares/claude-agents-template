# Session Log

Append-only: one entry per session, newest entry at the end. Never edit or
delete past entries. Card status lives in each card's frontmatter, not here —
this log records what the cards can't: what happened, what was left half-done,
and why. Protocol: `CLAUDE.md` §10.

Entry format:

```markdown
## YYYY-MM-DD HH:MM — <card id or topic>
- Done: ...
- In progress: ... (exact state where work stopped)
- Blocked: ... (reason)
- Next: ...
- Learnings: agent or template failures observed in this session
- Metrics:
  - card: CAT-002
  - design: orchestrator-subagent
  - outcome: done
  - acceptance: 3/4
  - qa_rejections: 1
  - human_interventions: 2
  - post_delivery_fixes: human:
  - agents:
    - orchestrator-architect: tokens=91342 duration=14m05s
    - backend-architect: tokens=48210 duration=6m12s
    - product-qa-reviewer: tokens=? duration=?
  - session_total: tokens=? duration=?
```

Metrics — same fields in every entry, so runs of the same card compare
(`scripts/session-metrics.py` prints them as a table, `--csv` as CSV):
- `card`: card ID or `none`. `design`: short free text naming the setup
  under test. `outcome`: `done` | `in_progress` | `blocked`.
- `acceptance`: scenarios approved in `product-qa-reviewer`'s first review
  / total. `qa_rejections`, `human_interventions` (stops or questions to the
  human), `post_delivery_fixes` (fixes the human asked for after delivery;
  may be filled in later): counts.
- `agents`: one line per subagent used, the orchestrator included, with the
  tokens and duration its Agent tool result reported. `session_total`: the
  whole session.
- Never estimate a number. A whole field you can't measure is `human:`; a
  value inside `agents` or `session_total` you can't measure is `?`. The
  human fills both in later, from the agent map.

<!-- New entries go below this line. -->

## 2026-11-30 09:15 — CAT-001
- Done: category model and repository.
- In progress: none.
- Blocked: none.
- Next: CAT-002.
- Learnings: none.

## 2026-12-20 10:00 — CAT-002
- Done: category listing rendered.
- In progress: none.
- Blocked: none.
- Next: CAT-003.
- Learnings: QA caught a missing empty state.
- Metrics:
  - card: CAT-002
  - design: orchestrator-subagent
  - outcome: done
  - acceptance: 3/4
  - qa_rejections: 1
  - human_interventions: 2
  - post_delivery_fixes: 0
  - agents:
    - orchestrator-architect: tokens=91342 duration=14m05s
    - frontend-engineer: tokens=48210 duration=6m12s
    - product-qa-reviewer: tokens=20113 duration=2m40s
  - session_total: tokens=163020 duration=25m31s

## 2026-12-21 16:30 — CAT-002
- Done: category listing rendered.
- In progress: none.
- Blocked: none.
- Next: compare with the 2026-12-20 run.
- Learnings: none.
- Metrics:
  - card: CAT-002
  - design: orchestration-skill
  - outcome: done
  - acceptance: 4/4
  - qa_rejections: 0
  - human_interventions: 1
  - post_delivery_fixes: human:
  - agents:
    - frontend-engineer: tokens=41877 duration=5m03s
    - product-qa-reviewer: tokens=? duration=?
  - session_total: tokens=? duration=?
