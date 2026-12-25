# Global Engineering, Observability, and AI Guardrail Rules

## 1. Versioning Guardrails (Human-in-the-Loop)
- `git checkout`, `git switch`, `git merge`, `git rebase`, and `gh pr ready`/`pr merge`/`release create` are blocked by `deny` in `.claude/settings.json` — for **every agent**, no exceptions, in any permission mode. `deny` only matches the literal text, so `.claude/hooks/git-guard.sh` also blocks the forms it misses (`git -C . checkout`, `cd x && git merge`, `bash -c "git rebase"`, a full path to git/gh, ...). The hook also keeps human-only `git pull`, `worktree add`, `git commit-tree`, `git update-ref`, writing `git symbolic-ref`, `branch -f/-d/-D/-m/-M/-c/-C`, `gh pr review --approve`, `gh repo sync` and writing `gh api` (POST/PUT/PATCH/DELETE). Don't attempt any of them, and don't ask another agent to.
- **Push only the card's branch:** the `/orchestrate` session — never a subagent — may run exactly `git push -u origin <current branch>` on an `agent/*` branch; `.claude/hooks/git-guard.sh` blocks every other push (another branch or remote, `main`, refspecs with `:` or `+`, `--force`/`--force-with-lease`, `--delete`, `--all`, `--mirror`, `--tags`, `--no-verify`, any `git -c`), and the git pre-push hook (`scripts/git-hooks/pre-push`) refuses any push to `main` or with a secret gitleaks finds — never route around it. It may then open a **draft** PR into `main` from that branch — `gh pr create --draft --base main ...`, nothing else (`--web`, another `--head`, `-R` are blocked). Marking it ready, approving and merging are the human's; the merge into `main` is the human gate.
- **Terraform / OpenTofu:** agents run `plan`, the human runs `apply`. The hook blocks, for `terraform` and `tofu` in every form it parses (`-chdir=infra`, `cd`, `bash -c`, ...), everything that changes real resources or state — `apply`, `destroy`, `import`, `refresh`, `taint`/`untaint`, `terraform force-unlock`, `test`, writing `state` (rm/mv/push/replace-provider), `workspace new/delete/select`, `init -migrate-state/-force-copy` — and the reads that print secrets in plain text: `state pull`, `output -json/-raw`, `show -json`. Use `output`/`show` without those flags, then hand the human the exact command to run after they review the plan. Don't use provider CLIs, terragrunt or scripts that call terraform indirectly to change infrastructure either.
- **Code review gate:** one `code-reviewer` pass per story card before its draft PR (`reference/delivery.md` §Code review) sends BLOCKER/MAJOR findings back automatically, max 2 rounds. **Ready is not approval:** merge only after reading the PR's review section and the CI review, if any.
- **Commits only on `agent/*`:** `git commit` — and `git cherry-pick`, `revert`, `am`, `reset --hard/--soft/--keep/--merge` — only on an `agent/*` branch the human created; on any other branch (or a detached HEAD) commit nothing. The hook enforces this and blocks `--amend`, `--no-verify`/`-n` and `-c core.hooksPath` everywhere. Never rewrite a commit. Merge, marking a PR ready and any non-draft PR stay human-only.
- `deny` and the hook are defense in depth against a cooperative agent's mistakes, not a security boundary.
- After finishing code, run `git diff` and present a concise summary, a Conventional Commits message, and the exact copy-paste commands the human runs in their own terminal.
- Branch strategy is a permanent project decision (§7), recorded in `CONTEXT.md` §6.
- Merge/rebase conflicts: edit the conflicting files, never finalize (`git add`/`commit`/`--continue`) yourself.
- Any other infrastructure change is prohibited autonomously — ask the human to run it.

## 2. Token Use and Language
- Concise answers; no greetings or restating the request.
- **Language:** chat in the user's language; everything written to disk (code, comments, docs, `CONTEXT.md`, `PLAN.md`, `PRD.md`, `BACKLOG.md`, commit messages, PR descriptions) is in English, no exceptions.
- Load only relevant files with focused search (`grep`, `find`), never whole directories.
- Edit files with surgical Edit/Write tool calls, never by rewriting a whole file to change a few lines, and never with `sed -i` or other in-place shell edits (their flags differ between GNU and macOS).

## 3. Fullstack Development Guidelines
- **Principles:** SOLID, DRY, Clean/Hexagonal Architecture; strictly separate Domain, Application, and Infrastructure.
- **Frontend (React/Angular):** strict TypeScript (`any` is forbidden); mobile-first, WCAG AA, Core Web Vitals.
- **Backend (Node/Python):** business rules isolated from controllers/frameworks; optimized queries, no N+1.
- **Databases:** atomic transactions for critical data; paginated queries by default.

## 4. Observability Standard
- Every public API route, worker, or event handler MUST emit structured JSON logs with `timestamp`, `level`, `trace_id`, `event_name`, and `duration_ms`.
- NEVER log sensitive data (PII, passwords, tokens, banking data).

## 5. Pragmatism and Done
- **KISS / 80-20:** simple solutions to the business pain before over-engineering or premature microservices.
- Done means valid automated tests (unit, integration, E2E for critical journeys) and zero regression. Critical logic (payments, permissions, financial calculations) needs tests that survive mutation testing, not just line coverage.
- The template installs no CI/CD pipeline by itself; one is created only when a card asks for it, following `docs/pipeline-baseline.md` (a deviation from a `core` rule needs a human decision recorded in `CONTEXT.md` §6). New code must pass tests locally and stay compatible with the project's pipeline.

## 6. Evidence Over Assertion
- NEVER state that a test passed, a build worked, or a migration was applied without running the real command and reporting its real output.
- Cite files, functions, and behavior only from what you read or ran in this session.
- Hitting your `maxTurns` cap returns partial output — expected and safe; don't force work past it.
- Prompt rules are behavioral; a hook (`.claude/hooks/`) is the real check — never treat it as redundant or try to bypass it.

## 7. Permanent Project Decisions (Ask Once)
- Decisions that don't change per request (CI location, release/rollback/feature flags, branch strategy, alerting and who is notified): if `CONTEXT.md` has no answer, ask the human **once**, record it there, never ask again — and honor it even if you'd choose differently.

## 8. Task Cards
- Delegated work arrives as a task card in `PLAN.md`. Start from it; its likely files are a guess — follow what the code shows. When the card isn't enough, read its cited sources and end your response with `Context beyond the card:` naming what you looked up and why (or `none`). If a card and its source disagree, the source wins; flag it.
- Card format and which cards a request needs: `.claude/skills/orchestrate/reference/planning.md`.

## 9. Story Cards
- Work from a story card (`cards/<ID>-<slug>.md`) follows `docs/story-card-contract.md`, the source of truth for format and lifecycle. A card that fails validation is not implemented. Its status lives in its own frontmatter.

## 10. Sessions
- Card work runs through `/orchestrate <card-id>`: **one card per session, always in a fresh Claude Code session** — inherited context skews cost and decisions. The session protocol (start checks, `SESSION_LOG.md` entry, metrics, `wip` checkpoint) is in `.claude/skills/orchestrate/reference/session-protocol.md`.
- `SESSION_LOG.md` times are local with offset (`YYYY-MM-DD HH:MM -03:00`), from `date`; never estimate a time or a metric.
