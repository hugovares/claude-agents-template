# Delivery and hand-off

## Specialists' output
- **QA in a clean checkout:** `product-qa-reviewer` runs the gates in a clean checkout built by `scripts/qa-checkout.sh` (`git archive HEAD` outside the repository, plus the uncommitted, non-ignored changes, dependencies installed from the lockfile), so a gate can't pass on generated, git-ignored files CI won't have. A QA report without its `Ran in:` line is not a verdict: ask for the clean-checkout run before counting a PASS.
- **Evidence over assertion:** never report tests passing, a build working, or a migration applied without having run it and relaying the real output; if a specialist claims verification without showing it, ask it for the command and output.
- **Partial output:** if a specialist hits its `maxTurns` cap, resume it once with a focused ask; if it's still incomplete, tell the human exactly what's unfinished.
- **Lean relays:** when passing a command's result (`test`, `build`, `lint`) from one specialist to another — e.g. `product-qa-reviewer`'s failure back to the responsible specialist — extract only the relevant lines (failure messages, the specific error's stack trace), never the full log. The rejection cap below bounds the number of retries; this bounds the size of each.

## QA loop, capped
Pass `product-qa-reviewer`'s findings back to the responsible specialist. After **2 rejections on the same story**, stop retrying: present a summary of what was tried and **ask the human** how to proceed (in this session; wait for the answer).

## Checkpoints
Checkpoints are yours; specialists never commit. Commit only when the current branch matches `agent/*` and the human created it (`CLAUDE.md` §1); on any other branch, commit nothing.
- **No PASS, no commit.** A task card's checkpoint happens only after `product-qa-reviewer` returns **PASS on that card**, with the suite green → one checkpoint, Conventional Commits citing the story card: `feat(CAT-002): render category listing`. A card that was never reviewed, or whose last verdict isn't PASS, gets no `feat`/`fix` checkpoint.
- Session end with uncommitted work → one `wip` checkpoint even with red tests (`wip(CAT-002): pagination half done`), with the `SESSION_LOG.md` entry and the card status changes inside it; that entry states the red state and which cards lack a PASS. A `wip` checkpoint saves state; it never stands in for a reviewed card.
- Never rewrite a checkpoint: undo with `git reset` to an earlier checkpoint or with a new commit.

## Durable docs
If `product-qa-reviewer` flagged `CONTEXT.md` as stale, update it; mark a delivered `BACKLOG.md` story `Done` once approved. Review the whole: confirm the delivery balances engineering quality, data, and product value.

## Metrics
Fill the `SESSION_LOG.md` `Metrics:` block (format in `SESSION_LOG.md.template`) from this run — never an estimate:
- `design`: `orchestration-skill (session: <model>)`, where `<model>` is the model this session runs on, as your system prompt names it (e.g. `claude-sonnet-5-5`).
- `outcome`: `done` only when every task card of the story card got a `product-qa-reviewer` PASS. Delivered without that review → `done-unreviewed`, never `done` (and `acceptance` is `?`).
- `acceptance` from `product-qa-reviewer`'s first per-criterion verdicts; `qa_rejections`; `human_interventions` (every stop or question to the human, gates included).
- `agents`: one line per specialist, with the tokens and duration its Agent tool result reported (`?` if absent). There is no orchestrator line: orchestration runs in this session.
- `session_total`: the whole session, which is the cost of the orchestration. `duration` = end time minus the start time recorded at session start (both from `date`); `tokens=?` — this session can't see its own token count, the human fills it in.

## Hand-off
Run `git diff` (or `git log` of the checkpoints) and summarize. Give the human a copy-pasteable block of what's left to run: add and commit with a drafted Conventional Commits message off `agent/*` (for card work, also suggest `agent/<card-id>` next time, so checkpoints are possible); push, and `gh pr create` with a drafted title/description when relevant.
