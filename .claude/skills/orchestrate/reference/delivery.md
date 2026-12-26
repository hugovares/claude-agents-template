# Delivery and hand-off

## Specialists' output
- **QA in a clean checkout:** `product-qa-reviewer` runs the gates in a clean checkout built by `scripts/qa-checkout.sh` (`git archive HEAD` outside the repository, plus the uncommitted, non-ignored changes, dependencies installed from the lockfile), so a gate can't pass on generated, git-ignored files CI won't have. A QA report without its `Ran in:` line is not a verdict: ask for the clean-checkout run before counting a PASS.
- **Evidence over assertion:** never report tests passing, a build working, or a migration applied without having run it and relaying the real output; if a specialist claims verification without showing it, ask it for the command and output.
- **Partial output:** if a specialist hits its `maxTurns` cap, resume it once with a focused ask; if it's still incomplete, tell the human exactly what's unfinished.
- **Lean relays:** when passing a command's result (`test`, `build`, `lint`) from one specialist to another — e.g. `product-qa-reviewer`'s failure back to the responsible specialist — extract only the relevant lines (failure messages, the specific error's stack trace), never the full log. The rejection cap below bounds the number of retries; this bounds the size of each.

## Red step (story cards with `type: feature` or `critical: true`)
`planning.md` §2a plans one test task card per implementing specialist, all before any implementation card. `product-qa-reviewer` gives each one `RED-OK` or `RED-FAIL`, in a clean checkout (`scripts/qa-checkout.sh`): every new test fails, and fails for the right reason (an assertion, or a missing symbol the implementation must provide), not a syntax error, a broken import of an existing module, or a test that cannot fail. `RED-OK` lists each test and the AC it covers (a `PENDING-PLATFORM` AC is listed as such). `RED-FAIL` goes back to the same specialist with the failing tests named; it counts as a QA rejection (next section). Only after **every** test card is `RED-OK` does the session make the one red checkpoint (§Checkpoints), then the implementation cards run. A card that is neither `feature` nor `critical` has no red step and records `tdd: exempt`.

**The lock.** The test files committed in the red checkpoint do not change afterwards in the card. If a specialist or `product-qa-reviewer` finds a test wrong (a defect in the test, not a test bent to fit the code), the specialist asks, `product-qa-reviewer` approves or refuses, and on approval the specialist edits the test and the session records it in that checkpoint's commit message as a trailer line: `Test-change: <file> — <reason> — approved by product-qa-reviewer`. A changed locked test without its trailer is a BLOCKER for `code-reviewer`, and `scripts/tdd-check.py` fails.

## QA loop, capped
Pass `product-qa-reviewer`'s findings back to the responsible specialist. A `RED-FAIL` is a rejection like any other. After **2 rejections on the same story**, stop retrying: present a summary of what was tried and **ask the human** how to proceed (in this session; wait for the answer).

**An edit after a PASS goes back to QA.** Any edit made after `product-qa-reviewer` returned PASS on a task card — a fix, however small, a comment-level tidy-up, a spec or doc change the PASS covered — is sent back to `product-qa-reviewer` for the affected criteria before the next checkpoint (a gate re-run in a clean checkout, a per-criterion verdict). Nothing ships on a PASS that predates the code it covers; the session never judges "too small to re-check".

## Code review
Once per story card (path A and B; never path C), when **every task card of the card has a `product-qa-reviewer` verdict of PASS** (`PENDING-PLATFORM` counts as reviewed for this purpose; a test task card's verdict is `RED-OK`) and each has its checkpoint. The reviewer checks the lock by reading git (`git diff <red-sha>..HEAD` over the red checkpoint's files, and the commit messages for `Test-change:` trailers); it is never handed `scripts/tdd-check.py` output, a QA verdict or `PLAN.md`. `code-reviewer` (Opus, read-only) judges the whole card diff and decides whether the work goes back for rework; the human decides only the irreversible steps and reads the summary it produces.
1. **Skip.** `git diff --name-only main...HEAD` (the project's base branch if not `main`), ignoring `PLAN.md`, `SESSION_LOG.md`, `REVIEW_INBOX.md`, `CONTEXT.md` and `BACKLOG.md`: if every remaining file is under `cards/` or `docs/`, don't call the reviewer. Record `review: SKIPPED (docs-only diff)` (`review_rounds: 0`) and go to Push and draft PR.
2. **Round 1.** Delegate to `code-reviewer` giving it **only**: the card path, the base ref, the round, and the diff command `git diff main...HEAD -- . ':(exclude)PLAN.md' ':(exclude)SESSION_LOG.md' ':(exclude)REVIEW_INBOX.md'`. Never `PLAN.md`, a specialist's report or a QA verdict — independence is the point. Off `agent/*` nothing is committed, so `main...HEAD` is empty: the diff command is `git diff HEAD` (tell it to list untracked files with `git status --short` too), and a fix round has no `fix(...)` checkpoint — the human commits it. It answers in the fixed block of its agent file (`REVIEW:`, `ROUND:`, `FINDINGS:`, the findings, `RISK:`). A reply that doesn't parse is not a verdict: ask once for the block, then stop and ask the human.
3. **Findings.** `APPROVED` → step 6. `CHANGES-REQUESTED`: every BLOCKER and MAJOR goes back, automatically, without asking the human. Group them by `owner:` and append one task card per owner to `PLAN.md` (minimal card, `planning.md` §1): the finding lines verbatim, their `file:line`, "fix only these", and the original card's `out_of_scope`. MINOR and DOUBT don't trigger rework; keep them for the PR and for the review inbox (step 6). A fix the finding assigns to the human is a DOUBT, not rework.
4. **Re-check.** Send `product-qa-reviewer` the fix cards: it re-checks only the acceptance criteria and tests the fixes touch, gates in a clean checkout as always. Its rejections follow §QA loop, capped, counted apart from review rounds.
5. **Checkpoint** after that PASS: `fix(<ID>): address review findings` (§Checkpoints). Then **round 2**, same inputs plus the reviewer's own round-1 block verbatim and the commit round 1 reviewed. It reviews the diff since then, marks every round-1 finding of every severity `[RESOLVED]` or `[OPEN]`, and may raise new findings only on code changed since. If round 2 still has a BLOCKER or MAJOR (open or new), **stop and ask the human** with the open findings (counts toward `human_interventions`); no third round. If the session ends before the human answers, the entry is `blocked-on-human-decision` and `card-branch-guard.sh` refuses the next `/orchestrate` until a commit touches the card: the human records the decision on the open findings as a checked item in the card's `## Open questions` — `- [x] Review finding <file:line>: <decision> — <why>` — and commits it, which unblocks the guard and leaves the decision in the repository. Anything else → step 6.
6. **Capture, then keep for the PR.** Unless the review was SKIPPED (nothing to capture), pipe the reviewer's block(s) into the review inbox, whatever the verdict — an `APPROVED` review still has MINORs and DOUBTs:
   ```bash
   python3 scripts/review-inbox.py add-local --card <ID> --ref "$(git rev-parse --short HEAD)" <<'EOF'
   <the reviewer's block verbatim — round 1, then round 2 if there was one>
   EOF
   ```
   The block goes through a quoted heredoc (`<<'EOF'`), never inside double quotes: it quotes repository text, and the shell expands `$(...)`, backticks and `$VAR` inside double quotes, which would run a command or leak an environment value into the committed `REVIEW_INBOX.md`.
   **Verbatim means verbatim:** paste each block exactly as the reviewer returned it — never shortened, summarized, reworded or trimmed, even to save tokens. `add-local` compares each block's `FINDINGS:` counts with the finding lines it parsed and warns when they differ (the block was edited or truncated); a warning there is a defect of this session: say so in `Learnings:`, and pass the block again as returned.
   Pass **both** blocks when there were two rounds: round 2 only reports new findings, so round 1's MINOR and DOUBT would be lost with the round-2 block alone. The script captures MINOR and DOUBT only, skips a round-1 MINOR/DOUBT that round 2 reports `[RESOLVED]` (fixed: nothing left to triage; an `[OPEN]` one is captured), ignores BLOCKER, MAJOR, `[RESOLVED]` and `[OPEN]` lines, and adds a finding once even if it appears in both. It is the only writer of `REVIEW_INBOX.md`'s item lines: never format one by hand (`delegation-guard.sh` lets this session write the file, for the script's output and the human's triage, not for hand-typed items). The file goes into the next checkpoint (`session-protocol.md` §End). Capture never stops the card; if the script fails, say so in `Learnings:` and go on. A BLOCKER or MAJOR from this review never enters the inbox.
   **Keep for the PR:** the verdict, the number of rounds, the round-1 counts, how many findings were fixed, the open MINORs and DOUBTs, and the `RISK:` line. Metrics: §Metrics.

The reviewer never edits and never commits; you write the cards and the checkpoint.

## Checkpoints
Checkpoints are yours; specialists never commit. Commit only when the current branch matches `agent/*` and the human created it (`CLAUDE.md` §1); on any other branch, commit nothing.
- **Red checkpoint (the one exception to "no PASS, no commit"):** once every test task card of an in-scope card is `RED-OK`, one commit `test(<ID>): failing tests for AC-1..AC-n` (the AC range the tests cover), holding only the test files. The suite is red on purpose at this commit; `RED-OK` is the verdict that stands in for PASS. No `feat`/`fix` checkpoint exists before it: `scripts/tdd-check.py` fails otherwise.
- **`Test-change:` trailer.** A later commit that changes a locked test carries, as the last lines of its message, one `Test-change: <file> — <reason> — approved by product-qa-reviewer` line per file (only after `product-qa-reviewer` approved the change, `§Red step`).
- **No PASS, no commit.** A task card's checkpoint happens only after `product-qa-reviewer` returns **PASS on that card**, with the suite green → one checkpoint, Conventional Commits citing the story card: `feat(CAT-002): render category listing`. A card that was never reviewed, or whose last verdict isn't PASS, gets no `feat`/`fix` checkpoint. One exception: a `PENDING-PLATFORM` verdict (no criterion FAIL, every other criterion PASS, some awaiting proof on the real platform) gets its checkpoint too — the human needs the code committed and pushed to run the proof — but the story card stays `in_progress` (see §Platform proof).
- A review round that sent work back ends in **one** checkpoint, `fix(<ID>): address review findings`, only after `product-qa-reviewer` PASSes the fix cards.
- Session end with uncommitted work → one end checkpoint, with the `SESSION_LOG.md` entry, the card status changes and any `REVIEW_INBOX.md` change inside it. Its type says whether the work is finished: `wip(<ID>): ...` when work is unfinished or any task card lacks a PASS, even with red tests (`wip(CAT-002): pagination half done`; the entry states the red state and which cards lack a PASS); `chore(<ID>): close session and log` when **every** task card has a PASS (session outcome `done` or `pending-platform-proof`). A `wip` checkpoint saves state; it never stands in for a reviewed card, and a finished card is never closed with `wip`.
- Never rewrite a checkpoint: undo with `git reset` to an earlier checkpoint or with a new commit.

## Platform proof
Some criteria only prove themselves off this machine (a GitHub workflow, a deploy, an external API). `product-qa-reviewer` gives those `PENDING-PLATFORM` with exact proof steps instead of PASS. While any criterion is pending:
- The story card is **not** `done`: its `status:` stays `in_progress` and the session's `outcome` is `pending-platform-proof`.
- The hand-off lists the proof steps per pending criterion, verbatim from QA. Steps for a criterion that depends on git history (e.g. a secret scanner over past commits) use a throwaway branch that is never merged and is deleted after.
- The session's `SESSION_LOG.md` entry gets one `Human proof: <criterion> — human:` line per pending criterion (format in `SESSION_LOG.md.template`); `scripts/check-session-log.py --session` fails the entry without one, or with anything but `human:` as the value (`session-protocol.md` §End step 4).
- **The proof is recorded after the merge.** Pushing it to the card's branch once the PR is ready triggers a second CI review and duplicates its comment, so **never push to the card's branch after ready**. The human merges the PR, runs the steps, then records the proof in a closing PR from a new branch, titled `docs(<ID>): record platform proof and close the card`: each `Human proof:` (where it was proven, the evidence), any `Human decision:`, the card's `status: done`, the `BACKLOG.md` story `Done` and any inbox triage (`scripts/review-inbox.py triage`) — so a reviewer who only reads the repository sees the proof and the decision. Don't fill or mark any of them on their behalf.

## Durable docs
If `product-qa-reviewer` flagged `CONTEXT.md` as stale, update it; mark a delivered `BACKLOG.md` story `Done` once approved. Review the whole: confirm the delivery balances engineering quality, data, and product value.

## Metrics
Fill the `SESSION_LOG.md` `Metrics:` block (format in `SESSION_LOG.md.template`) from this run — never an estimate:
- `design`: the line `python3 scripts/session-tokens.py --log` prints, as printed — the template's current design (defined once, `DESIGN` in that script) and the session's model read from its transcript. Never type the design or the model yourself. Only if the human's prompt names a design for this run (an experiment) pass it: `--design <name>`.
- `outcome`: `done` only when every task card of the story card got a `product-qa-reviewer` PASS and the code review is `APPROVED`, `SKIPPED`, or ended with no BLOCKER/MAJOR open. A round-2 stop awaiting the human → `blocked-on-human-decision`. Delivered without that review → `done-unreviewed`, never `done` (and `acceptance` is `?`). Any criterion `PENDING-PLATFORM` → `pending-platform-proof` (card stays `in_progress`).
- `tdd`: run `python3 scripts/tdd-check.py --card <ID>` (with `--test-cmd` per command unless `CONTEXT.md` §5 records them, `--install-cmd` when a clean checkout needs one) and copy its verdict: `tdd: red-proven (...)` → `red-proven`; `tdd: exempt (...)` → `exempt`; it fails, or the session never reached a code-changing task card → `missing`, with the printed problems in `Learnings:`. Never type `red-proven` without having run it.
- `acceptance` from `product-qa-reviewer`'s first per-criterion verdicts — only PASS counts as approved (a `RED-OK` is not a criterion verdict); a `PENDING-PLATFORM` criterion is not approved; `qa_rejections` (a `RED-FAIL` counts); `human_interventions` (every stop or question to the human, gates included).
- Code review, from `code-reviewer`'s block, never an estimate: `review_rounds` (rounds actually run; `0` when SKIPPED), `review_findings` (round 1 counts, `blocker=<n> major=<n> minor=<n> doubt=<n>`; `skipped` when SKIPPED), `review_fixed` (BLOCKER and MAJOR findings reported `[RESOLVED]`, or fixed and not re-raised after round 1), `review_escaped: human:` (left for the human, like `post_delivery_fixes`). A card that never reached the review (path C, a stop before it) leaves the four fields out. `python3 scripts/check-session-log.py --session` verifies the entry before the end checkpoint (`session-protocol.md` §End step 4).
- Tokens: run `python3 scripts/session-tokens.py --log` as the last step before writing the entry. It reads this session's transcript and its subagents' (`$CLAUDE_CODE_SESSION_ID`) and prints the `design`, `agents` and `session_total` lines, tokens as `tokens=<total> (in=<n> cc=<n> cr=<n> out=<n>)`. Copy them as printed — never the token count an Agent tool result reports (that is the subagent's last context, not its consumption). If it exits 1, write `design: <design> (session: ?)` and `tokens=?`, and say why in Learnings.
- `agents`: the script's lines, one per specialist type with `model=` read from its transcripts, each followed by `duration=` from its Agent tool results (`?` if absent). There is no orchestrator line: orchestration runs in this session.
- `session_total`: the script's line — the main session plus every subagent — followed by `duration=` (end time minus the start time recorded at session start, both from `date`).

## Push and draft PR
On an `agent/*` branch, once the session's last checkpoint is made (`session-protocol.md` §End step 6), publish it for review. Only these commands, only from this session — `git-guard.sh` blocks every other form, and the git pre-push hook checks the push again:
1. `git push -u origin <current branch>`. If it's refused (the pre-push hook found a secret, gitleaks is missing, the remote rejected it, no credentials), stop: show the human the refusal as printed and ask how to proceed (counts toward `human_interventions`). Never retry another way — another remote or refspec, `--no-verify`, `git -c`, a script.
2. `gh pr view --json url,isDraft` — if this branch already has a PR, the push updated it: don't open another; give its URL in the hand-off.
3. Otherwise open it as a draft into `main`, the body passed inline so nothing is written to the repository:
   ````bash
   gh pr create --draft --base main --title "feat(CAT-002): browse products by category" --body "$(cat <<'EOF'
   ## Risk summary
   <what changed, up to 3 lines>
   Risk areas: <the reviewer's RISK line, or "not reviewed">
   Suggested human review: deep | summary — <why>

   ## Code review
   Verdict: <APPROVED | CHANGES-REQUESTED, round 2 | SKIPPED (docs-only diff)>, rounds: <n>
   Fixed: <the BLOCKER/MAJOR findings fixed, one line each, or None.>
   Open MINOR: <file:line — problem, or None.>
   DOUBT: <the questions for the human, or None.>

   ## Card
   CAT-002 — <the card's title and goal, two or three lines from the card>
   Test-first: <red-proven | exempt | missing> — red checkpoint <sha>, spec docs/specs/<capability>.md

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
   **Review depth:** *deep* when the card is `critical: true`, has a migration (`RISK:` has `schema/migration`) or touches infra or secrets (`RISK:` has `infra` or `secrets`); otherwise *summary*. The reviewer proposes areas, the card's frontmatter and the diff decide. Both new sections come first, so the reader sees risk before the criteria table.
   Title: Conventional Commits with the card ID as scope (`feat`, or `fix` for a defect card). Statuses are `product-qa-reviewer`'s latest per-criterion verdicts; a criterion with no verdict yet (a `wip` session) is `not reviewed`. No pending proof → write `None.` under that heading. Like everything on disk, the PR is in English (`CLAUDE.md` §2).
   If the base isn't `main` (the project's default branch is another), don't open it: give the human the drafted title and body instead.

Off `agent/*` nothing was committed, so there is nothing to push: the hand-off gives the human the commands instead.

## Hand-off
Run `git diff` (or `git log` of the checkpoints) and summarize. If `review-inbox.py status` printed `triage due` at session start, say so once, in one line, with its reason; the triage is the human's, at the end of the release or when due (`docs/story-card-contract.md` §9.1). If any criterion is `PENDING-PLATFORM`, list its proof steps first, and say the card stays `in_progress` until the human merges, runs the proof and records it — `Human proof:` (and `Human decision:` if they made a call) in the `SESSION_LOG.md` entry, `status: done` — in a closing PR (`docs(<ID>): record platform proof and close the card`), never by pushing to the card's branch after ready.
- **Draft PR opened or updated:** give its URL, the code-review verdict (rounds, what was fixed, open DOUBTs) and the suggested review depth, and the human's next steps: read the PR's "Risk summary" and "Code review" sections (in full, if the depth is *deep*); mark it ready for review (`gh pr ready <number>` or the button — that's what triggers automatic reviewers, if the repository has any); then decide the merge. **Ready is not approval:** say plainly that the merge happens only after they have read the review section and the CI review, if the repository runs one (a second opinion, not the gate). Ready, approval and merge are theirs alone.
- **Off `agent/*`:** give a copy-pasteable block of what's left to run: add and commit with a drafted Conventional Commits message (for card work, also suggest `agent/<card-id>` next time, so checkpoints and the draft PR are possible); push, and `gh pr create --draft` with a drafted title/description when relevant.
