# Analysis and readiness (path B and greenfield)

1. `product-analyst` turns the request, PRD, or spec into `BACKLOG.md` stories with acceptance criteria.
2. `solutions-architect` assesses the story or batch being tackled — or, on greenfield, designs `ARCHITECTURE.md`. When it reports significant impact (breaking change, migration, new service boundary), and always after a new reference architecture, **ask the human to approve it** and wait; continue only on their go-ahead.
3. **Readiness gate**, once per batch, before `PLAN.md`: `product-qa-reviewer` runs the readiness check.
   - `PASS` → proceed.
   - `CONCERNS` → present the risks and **ask the human** whether to proceed; proceed only on their go-ahead.
   - `FAIL` → route each finding once to the owner it names (`product-analyst`, `solutions-architect`, or the human for business decisions), re-run the check once, and if it still fails, present the findings and **ask the human** how to proceed.
   - The verdict covers the whole batch: don't carve out the stories that passed and plan them on your own — narrowing the batch is the human's call.

Path A never runs this gate.
