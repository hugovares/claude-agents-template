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
- **No PASS, no commit.** A task card's checkpoint happens only after `product-qa-reviewer` returns **PASS on that card**, with the suite green → one checkpoint, Conventional Commits citing the story card: `feat(CAT-002): render category listing`. A card that was never reviewed, or whose last verdict isn't PASS, gets no `feat`/`fix` checkpoint. One exception: a `PENDING-PLATFORM` verdict (no criterion FAIL, every other criterion PASS, some awaiting proof on the real platform) gets its checkpoint too — the human needs the code committed and pushed to run the proof — but the story card stays `in_progress` (see §Platform proof).
- Session end with uncommitted work → one `wip` checkpoint even with red tests (`wip(CAT-002): pagination half done`), with the `SESSION_LOG.md` entry and the card status changes inside it; that entry states the red state and which cards lack a PASS. A `wip` checkpoint saves state; it never stands in for a reviewed card.
- Never rewrite a checkpoint: undo with `git reset` to an earlier checkpoint or with a new commit.

## Platform proof
Some criteria only prove themselves off this machine (a GitHub workflow, a deploy, an external API). `product-qa-reviewer` gives those `PENDING-PLATFORM` with exact proof steps instead of PASS. While any criterion is pending:
- The story card is **not** `done`: its `status:` stays `in_progress` and the session's `outcome` is `pending-platform-proof`.
- The hand-off lists the proof steps per pending criterion, verbatim from QA. Steps for a criterion that depends on git history (e.g. a secret scanner over past commits) use a throwaway branch that is never merged and is deleted after.
- The session's `SESSION_LOG.md` entry gets one `Human proof: <criterion> — human:` line per pending criterion (format in `SESSION_LOG.md.template`).
- The human runs the steps and, once proven, fills each `Human proof:` (where it was proven, the evidence) and any `Human decision:` (what was decided and why) in that entry, then sets the card's `status: done` and the `BACKLOG.md` story `Done` themselves — so a reviewer who only reads the repository sees the proof and the decision. Don't fill or mark any of them on their behalf.

## Durable docs
If `product-qa-reviewer` flagged `CONTEXT.md` as stale, update it; mark a delivered `BACKLOG.md` story `Done` once approved. Review the whole: confirm the delivery balances engineering quality, data, and product value.

## Metrics
Fill the `SESSION_LOG.md` `Metrics:` block (format in `SESSION_LOG.md.template`) from this run — never an estimate:
- `design`: the line `python3 scripts/session-tokens.py --log` prints, as printed — the template's current design (defined once, `DESIGN` in that script) and the session's model read from its transcript. Never type the design or the model yourself. Only if the human's prompt names a design for this run (an experiment) pass it: `--design <name>`.
- `outcome`: `done` only when every task card of the story card got a `product-qa-reviewer` PASS. Delivered without that review → `done-unreviewed`, never `done` (and `acceptance` is `?`). Any criterion `PENDING-PLATFORM` → `pending-platform-proof` (card stays `in_progress`).
- `acceptance` from `product-qa-reviewer`'s first per-criterion verdicts — only PASS counts as approved; a `PENDING-PLATFORM` criterion is not approved; `qa_rejections`; `human_interventions` (every stop or question to the human, gates included).
- Tokens: run `python3 scripts/session-tokens.py --log` as the last step before writing the entry. It reads this session's transcript and its subagents' (`$CLAUDE_CODE_SESSION_ID`) and prints the `design`, `agents` and `session_total` lines, tokens as `tokens=<total> (in=<n> cc=<n> cr=<n> out=<n>)`. Copy them as printed — never the token count an Agent tool result reports (that is the subagent's last context, not its consumption). If it exits 1, write `design: <design> (session: ?)` and `tokens=?`, and say why in Learnings.
- `agents`: the script's lines, one per specialist type with `model=` read from its transcripts, each followed by `duration=` from its Agent tool results (`?` if absent). There is no orchestrator line: orchestration runs in this session.
- `session_total`: the script's line — the main session plus every subagent — followed by `duration=` (end time minus the start time recorded at session start, both from `date`).

## Push and draft PR
On an `agent/*` branch, once the session's last checkpoint is made (`session-protocol.md` §End step 5), publish it for review. Only these commands, only from this session — `git-guard.sh` blocks every other form, and the git pre-push hook checks the push again:
1. `git push -u origin <current branch>`. If it's refused (the pre-push hook found a secret, gitleaks is missing, the remote rejected it, no credentials), stop: show the human the refusal as printed and ask how to proceed (counts toward `human_interventions`). Never retry another way — another remote or refspec, `--no-verify`, `git -c`, a script.
2. `gh pr view --json url,isDraft` — if this branch already has a PR, the push updated it: don't open another; give its URL in the hand-off.
3. Otherwise open it as a draft into `main`, the body passed inline so nothing is written to the repository:
   ````bash
   gh pr create --draft --base main --title "feat(CAT-002): browse products by category" --body "$(cat <<'EOF'
   ## Card
   CAT-002 — <the card's title and goal, two or three lines from the card>

   ## Acceptance criteria
   | Criterion | Status |
   | --- | --- |
   | AC-1 <short name> | PASS |
   | AC-2 <short name> | PENDING-PLATFORM |

   ## Pending platform proof
   AC-2: <proof steps, verbatim from product-qa-reviewer>

   ## Session
   <outcome> — see the SESSION_LOG.md entry "<its heading>".
   EOF
   )"
   ````
   Title: Conventional Commits with the card ID as scope (`feat`, or `fix` for a defect card). Statuses are `product-qa-reviewer`'s latest per-criterion verdicts; a criterion with no verdict yet (a `wip` session) is `not reviewed`. No pending proof → write `None.` under that heading. Like everything on disk, the PR is in English (`CLAUDE.md` §2).
   If the base isn't `main` (the project's default branch is another), don't open it: give the human the drafted title and body instead.

Off `agent/*` nothing was committed, so there is nothing to push: the hand-off gives the human the commands instead.

## Hand-off
Run `git diff` (or `git log` of the checkpoints) and summarize. If any criterion is `PENDING-PLATFORM`, list its proof steps first, and say the card stays `in_progress` until the human proves it, fills `Human proof:` (and `Human decision:` if they made a call) in the `SESSION_LOG.md` entry, and marks it `done`.
- **Draft PR opened or updated:** give its URL and the human's next steps: review it on GitHub; mark it ready for review (`gh pr ready <number>` or the button — that's what triggers automatic reviewers, if the repository has any); then decide the merge. Ready, approval and merge are theirs alone.
- **Off `agent/*`:** give a copy-pasteable block of what's left to run: add and commit with a drafted Conventional Commits message (for card work, also suggest `agent/<card-id>` next time, so checkpoints and the draft PR are possible); push, and `gh pr create --draft` with a drafted title/description when relevant.
