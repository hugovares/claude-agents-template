# Global Engineering, Observability, and AI Guardrail Rules

## 1. Versioning Guardrails (Human-in-the-Loop)
- `git push`, `git checkout`, `git switch`, `git merge`, `git rebase`, and `gh pr create`/`pr merge`/`release create` are blocked by `deny` in `.claude/settings.json` — for **every agent**, no exceptions, in any permission mode. `deny` only matches the literal text, so `.claude/hooks/git-guard.sh` also blocks the forms it misses (`git -C . push`, `cd x && git push`, `bash -c "git push"`, a full path to git/gh, ...). The hook also keeps human-only `git pull`, `worktree add`, `git commit-tree`, `git update-ref`, writing `git symbolic-ref`, `branch -f/-d/-D/-m/-M/-c/-C`, `gh repo sync` and writing `gh api` (POST/PUT/PATCH/DELETE). They stay exclusively human. Don't attempt them, and don't ask another agent to run them either.
- **Terraform / OpenTofu:** agents run `plan`, the human runs `apply`. The same hook blocks, for `terraform` and `tofu` in every form it parses (`-chdir=infra`, `cd`, `bash -c`, ...), everything that changes real resources or state — `apply`, `destroy`, `import`, `refresh`, `taint`/`untaint`, `terraform force-unlock`, `test`, writing `state` (rm/mv/push/replace-provider), `workspace new/delete/select`, `init -migrate-state/-force-copy` — and the reads that print secrets in plain text: `state pull`, `output -json/-raw`, `show -json`. Use `output`/`show` without those flags (they mask sensitive values), then hand the human the exact command to run after they review the plan. Provider CLIs, terragrunt and scripts that call terraform indirectly are not covered: don't use them to change infrastructure either.
- **Checkpoint commits:** `git commit` — and `git cherry-pick`, `revert`, `am`, `reset --hard/--soft/--keep/--merge` — is allowed only on an `agent/*` branch the human created. `.claude/hooks/git-guard.sh` blocks it on any other branch (and on a detached HEAD), and blocks `--amend`, `--no-verify`/`-n` and `-c core.hooksPath` everywhere.
- **Checkpoint policy:** commit only when the current branch matches `agent/*` and was created by the human (suggested name: `agent/<card-id>`). On any other branch, commit nothing: hand off the diff and commands as below. This doesn't conflict with the branch strategy: the strategy decides where work happens, this policy only whether the agent commits.
  - Each task card done with the test suite green → one checkpoint, Conventional Commits citing the card: `feat(CAT-002): render category listing`.
  - Session end with uncommitted work → one `wip` checkpoint even with red tests (`wip(CAT-002): pagination half done`), and its `SESSION_LOG.md` entry states that state.
  - Never rewrite a checkpoint: undo with `git reset` to an earlier checkpoint (allowed on `agent/*`) or with a new commit.
  - Push, merge and opening a PR stay human-only.
- The text-pattern `deny` and the hook are defense in depth against a cooperative agent's mistakes, not an absolute security boundary. The strongest protection against push is the agent having no push credentials.
- **Why `deny` and not `ask`:** we already tried "ask, then execute" (one agent asks, waits for approval, another agent executes) and it failed in practice — a delegated sub-agent can't actually pause and wait for a live reply from the user; it runs to completion and returns a single result. This holds even when the user explicitly mentions the agent (`@backend-architect`) mid-session — it's still a sub-agent invocation, not a main session capable of pausing. Only `deny` guarantees this mechanically, regardless of how the agent was invoked.
- After finishing the code, run `git diff` (read-only, no risk) and present a concise summary of the changes, along with a suggested commit message (Conventional Commits) and the exact commands — ready to copy and paste — that the user should run themselves, in their own terminal.
- Branch strategy (feature/fix + PR vs. straight to main) is a permanent project decision, not a per-request choice — it follows the §7 pattern: ask once, record the answer in `CONTEXT.md` §6, and follow that answer silently from then on.
- If the user asks for help with a merge/rebase conflict, edit the conflicting files — never finalize (`git add`/`commit`/`--continue`) it yourself.
- Any other infrastructure change remains prohibited autonomously — always ask the user to run it manually.

## 2. Rational Token Use & Efficiency (Context Routing)
- Concise, to-the-point responses. Skip greetings or verbose explanations of what was asked.
- **Language:** chat with the user in whatever language they use (e.g. Portuguese) — but every artifact written to disk (code, comments, identifiers, documentation, `CONTEXT.md`, `PLAN.md`, `PRODUCT_BRIEF.md`, `PRD.md`, `BACKLOG.md`, `ARCHITECTURE.md`, `ARCHITECTURE_IMPACT.md`, commit messages, PR descriptions) is always in English, no exceptions. Chat and repository deliberately follow different languages.
- Don't read entire directories unnecessarily. Use focused search tools (`grep`, `find`) to load only relevant files.
- NEVER rewrite entire files to change a few lines. Use surgical, patch-style edits or block substitutions.
- **Lean command output between agents:** when relaying the result of a command (`test`, `build`, `lint`) to another agent — for example `product-qa-reviewer` handing a failure back for the `/orchestrate` session to relay to the responsible specialist — extract only the relevant lines (failure messages, the specific error's stack trace), never the full verbose log. This holds even within the retry cap of "Rejection loop, capped": that cap controls the *number* of retries, this one controls the *size* of each one — without both, an agent stuck in 1-2 retries can still reprocess thousands of log lines repeatedly.

## 3. Fullstack Development Guidelines (Software)
- **Principles:** Apply SOLID, DRY, and Clean/Hexagonal Architecture. Strictly separate Domain, Application, and Infrastructure.
- **Frontend (React/Angular):** Strict TypeScript typing (`any` is forbidden). Mobile-first, accessible (WCAG AA) interfaces focused on Core Web Vitals.
- **Backend (Node/Python):** Business rules isolated from controllers/frameworks. Optimized database queries, avoiding the N+1 problem.
- **Databases (SQL/NoSQL):** Atomic transactions for critical data. Paginated queries by default to preserve memory and response time.

## 4. Observability & Telemetry Standard (Data)
- Every public API route, worker, or event handler MUST emit structured JSON logs.
- Every log must mandatorily include: `timestamp`, `level`, `trace_id` (for correlation), `event_name`, and `duration_ms`.
- NEVER log sensitive data (PII, passwords, tokens, banking data) in application logs.

## 5. Product Vision & Pragmatism
- **80/20 Rule (KISS):** Prefer simple solutions that solve the business pain before suggesting over-engineering or premature microservices.
- No feature is considered done (Definition of Done) without valid automated tests (unit, integration, and, when the journey is critical, E2E) and a guarantee of zero regression.
- For critical business logic (payments, permissions, financial calculations), the test suite must be good enough to survive mutation testing, not just have line coverage — high coverage with weak tests goes unnoticed without it.
- This template does not create or manage a CI/CD pipeline — it assumes one already exists (or should exist) in the project. The agents' role is to ensure new code passes tests locally and is compatible with what the pipeline already validates, not to replace it.

## 6. Evidence Over Assertion (Anti-Hallucination)
- NEVER state that a test passed, a build worked, or a migration was applied without having actually run the real command and reporting its real output. "Should work" is not a verification.
- When citing an existing file, function, or behavior, base it on what was actually read/executed in this session — not on an assumption of how the code "probably" is.
- Every agent has a `maxTurns` cap (`.claude/agents/*.md`). If you hit that cap mid-task, your output comes back marked as partial — that's expected and safe; don't try to force more work past the cap to "finish at any cost."
- A prompt rule is behavioral reinforcement, not a technical guarantee. Where a hook is configured (`.claude/hooks/`, see `CONTEXT.md` §6), it runs in Claude Code's own runtime and can genuinely block the action (e.g., `git-guard.sh` blocking a commit outside `agent/*`) — treat that as the real check, not as something redundant or bypassable.

## 7. Permanent Project Decisions (Ask Once)
- Every project decision that doesn't change from request to request (where the CI pipeline lives, release/rollback/feature-flag strategy, branch strategy, where alerts are viewed, and who gets notified) follows the same pattern: if the corresponding `CONTEXT.md` section doesn't have an answer yet, ask the user **once**, record the answer there, and never ask again.
- Honor the answer even if you, the agent, think another choice would be better practice — it's not your call to insist.
- Every agent that owns one of these questions (the `/orchestrate` session for branch strategy, `devops-secops-engineer` for CI/release/storage, `backend-architect` for database conventions, `data-telemetry-architect` for observability) references this principle instead of re-explaining it.

## 8. Task Cards (Self-Contained Delegation)
- Every task in `PLAN.md` is a **task card**: everything the assigned specialist needs to do that task, so it doesn't have to rediscover the context — and so you, the human, can see exactly what each specialist was given. The `/orchestrate` skill writes them; this is how its token-stewardship rule becomes visible instead of living only inside a delegation prompt.
- **Full card** (analyzed work — path B, greenfield): goal; requirement IDs and acceptance criteria (`PRD.md` `FR-`/`NFR-` IDs, `BACKLOG.md` story); architecture constraints that apply (`ARCHITECTURE.md`, relevant `ARCHITECTURE_IMPACT.md` entry); project decisions that apply (`CONTEXT.md` sections); likely files; out of scope; expected tests. **Minimal card** (path A): goal, acceptance criterion, likely files — a card for a one-field validation that restates the whole architecture is ceremony, not context.
- **One card per specialist task, on either path.** Which cards a request needs is decided in `.claude/skills/orchestrate/reference/planning.md` §2.
- **Cite, don't just copy:** every excerpt carries its source (`PRD FR-3`, `ARCHITECTURE.md §Data model`, `CONTEXT.md §4`). If a card and its source disagree — say the PRD changed mid-batch — the source wins, and whoever notices flags it so the card gets refreshed.
- **Likely files are a guess:** they're written before anyone has explored the code. Follow what the code actually shows, and say so when it differs.
- **The card is a starting point, not a ceiling:** when it isn't enough, read the cited source (or whatever else the task genuinely needs) — and end your response with a `Context beyond the card:` line naming what you had to look up and why (or `none`). A missing constraint discovered this way is a card gap worth fixing, not something to work around silently.
- `product-qa-reviewer` checks each delivery against its card's acceptance criteria, closing the trace from requirement to story to card to diff.

## 9. Story Cards (Input Contract)
- Work that comes from a story card (`cards/<ID>-<slug>.md`) follows `docs/story-card-contract.md` — that file is the source of truth for card format, rules, and lifecycle; don't restate it elsewhere.
- A card that fails validation (frontmatter against `schemas/story-card.schema.json` plus the contract's body rules) is not implemented — report what fails instead.
- A card's status lives in its own frontmatter (`status:`), not in a separate tracker.

## 10. Session Protocol (Resume Without Memory)
- **Start:** read the last entry of `SESSION_LOG.md` (missing → first session: create it from `SESSION_LOG.md.template`), run `scripts/lint-cards.py`, run `scripts/cards-status.py`, and run the project's test suite (command in `CONTEXT.md`).
- If the linter or the tests fail, fixing that is the session's first job, before any card: linter errors go back to the card's human author (cards are their input contract, don't rewrite them), failing tests to the owning specialist.
- **End:** update `status:` in the frontmatter of every card touched, append an entry to `SESSION_LOG.md` (format in its header), then, on `agent/*` with work uncommitted, make the `wip` checkpoint (§1) so it holds the status and the entry too.
- **Metrics:** every entry ends with the `Metrics:` block (fields and rules in `SESSION_LOG.md.template`); never estimate a number. Orchestration runs in the main session via `/orchestrate`, so `agents` lists only the specialists and `session_total` is the orchestration's cost; `design` names the session model: `orchestration-skill (session: <model>)`.
