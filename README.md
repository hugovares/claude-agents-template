# Claude Agents Template Base 🚀

> **A reusable multi-agent setup for Claude Code: specialist sub-agents, engineering guardrails, and a human-in-the-loop workflow.**

`claude-agents-template` bootstraps a new project with a coordinated set of Claude Code sub-agents, a shared engineering rulebook (`CLAUDE.md`), and a project-context template (`CONTEXT.md`) — so every new repo starts with the same guardrails and specialist coverage instead of a blank `.claude/` folder.

---

## 🏛 Architecture

The suite follows a **Coordinator/Orchestrator pattern**, with the coordinator in your main session: the `/orchestrate` skill (`.claude/skills/orchestrate/`). Every request first goes through its triage step, which sorts it into one of three paths: straight to implementation, through requirements/architecture analysis first, or — if it's not asking for a code change at all — a read-only diagnostic that never touches the codebase. A product idea too vague to analyze gets sent to the `/discovery` skill first (Step 0).

**Step 0 — Discovery** (optional, for a vague product idea — no brief, PRD, or spec yet):

```text
[ vague idea ] --> [ /discovery skill, in the main session ]   conversation --> PRODUCT_BRIEF.md
               --> [ product-analyst: PRD mode ]               writes PRD.md
                   (always stops: you approve the PRD before any backlog is built)
               --> continues as path B below, from the approved PRD
```

**Step 1 — Triage** (`/orchestrate` reads the request and picks one path):

```text
[ /orchestrate <card or request> ] --> [ triage, in the main session ] --> one of:

  A) Simple, scoped, clear acceptance criterion
     --> go straight to Step 2 below.

  B) Ambiguous, multi-feature, or a PRD/spec document
     --> [ product-analyst ]        writes/updates BACKLOG.md
     --> [ solutions-architect ]    writes ARCHITECTURE_IMPACT.md
         (new project, no code yet? --> designs ARCHITECTURE.md instead)
         (significant impact / new design? --> asks you, waits for approval)
     --> [ product-qa-reviewer ]    readiness check on the batch: PASS / CONCERNS / FAIL
         (CONCERNS or FAIL? --> fix via owner, or asks you and waits)
     --> pick a story, go to Step 2 below.

  C) Diagnostic — audit, architectural/security/performance/test-quality
     recommendations, a system diagram, or a legacy-codebase review
     (no code change asked for)
     --> [ codebase-cartographer ]    a diagram, or CONTEXT.md for onboarding
     --> [ solutions-architect ]      architecture/performance/app-security
     --> [ devops-secops-engineer ]   infra/dependency security
     --> [ product-qa-reviewer ]      test coverage/quality
         (only the specialists the request actually needs get called —
         an unqualified "security audit" always calls both
         solutions-architect and devops-secops-engineer, not just one)
     --> one combined report or diagram returned to the user. Flow ends
         here: no PLAN.md, no delegation, no git diff.
```

**Step 2 — Implementation** (only reached from paths A or B above):

```text
                   [ /orchestrate (main session) ]  <-- writes PLAN.md, delegates via the Agent tool
                                 │
      ┌──────────────────────────┼──────────────────────────┬──────────────────────────┐
      ▼                          ▼                          ▼                          ▼
[backend-architect]      [frontend-engineer]      [ui-ux-design-system]      [data-telemetry-architect]
      │                          │                          │                          │
      └──────────────────────────┴──────────────────────────┴──────────────────────────┘
                                 │
                                 ▼  (code + tests)
                      [devops-secops-engineer]   <-- validates Docker / CI
                                 │
                                 ▼
                       [product-qa-reviewer]     <-- runs the test suite, checks each acceptance criterion
                                 │
                                 ▼
                 [ checkpoint commit per card ]  <-- only on an agent/* branch you created
                                 │
                                 ▼  (once per story card, after every task card has a QA verdict)
                          [code-reviewer]        <-- read-only, Opus, sees the diff but never PLAN.md or QA verdicts
                                 │  BLOCKER/MAJOR? --> task cards for the owner --> QA re-check --> `fix(<ID>)` checkpoint
                                 │                     --> round 2 (max 2; still blocked? the session asks you)
                                 ▼
        [ push agent/<card> + open a draft PR ]  <-- main session only; body starts with a risk summary and the review
                                 │
                                 ▼
        [ you read the review, mark ready, merge ]  <-- ready/approve/merge are denied for every agent
```

**Test-first gate and living specs.** For a card with `type: feature` or `critical: true`, the first task cards are **test task cards**, one per implementing specialist (backend and frontend → two), all before any implementation: acceptance tests written from the card's Gherkin, one or more per `AC-n`, named or tagged with the AC ID, no production code. `product-qa-reviewer` gives each one its own verdict, `RED-OK` or `RED-FAIL`, in a clean checkout: every new test must fail, for the right reason (an assertion or a missing symbol, not a syntax error, a broken import of an existing module, or a test that cannot fail). After all are `RED-OK`, the session makes one red checkpoint `test(<ID>): failing tests for AC-1..AC-n`; the implementation cards then run as before (QA PASS, `feat(<ID>)`). Those test files are **locked**: changing one later needs `product-qa-reviewer`'s approval (a wrong test, not a test bent to fit the code) and a `Test-change: <file> — <reason> — approved by product-qa-reviewer` trailer in the commit message; without it `code-reviewer` raises a BLOCKER (it reads git, not script output). `scripts/tdd-check.py --card <ID>` proves it mechanically (the red commit exists, comes before the first `feat`/`fix`, touches only test files, fails in a clean checkout, HEAD passes, the lock holds); `--test-cmd` is repeatable and defaults to every `Run ... Tests` bullet of `CONTEXT.md` §5 (`Run Tests`, `Run E2E Tests`); `product-qa-reviewer` runs it before its final PASS, and its result is the `tdd:` field of the session log (`red-proven`, `exempt`, `missing`). Other card types are exempt (`tdd: exempt`). Each capability also has a **living spec**, `docs/specs/<capability>.md` (from `docs/specs/TEMPLATE.md`): what it does today, its behaviours with card ID, AC IDs and test file, known limits, out of scope. A feature card declares `spec: <capability>`; the linter requires the file once the card leaves `todo` and that it mentions a `done` card; the implementing specialist updates it and `product-qa-reviewer` checks it matches the delivery. Finally, **any edit after a PASS, small fixes included, goes back to QA** for the affected criteria before the next checkpoint. Details: `docs/story-card-contract.md` §11.

**Code review gate.** `product-qa-reviewer` checks acceptance criteria, tests and scope; nobody used to review the *code* before the PR. `code-reviewer` does, once per story card, over `git diff main...HEAD`, on a different model than the authors (Opus vs. mostly Sonnet) to reduce shared blind spots. Findings are ranked BLOCKER, MAJOR, MINOR, DOUBT, each with `file:line`, why it matters, a fix and its owner. BLOCKER and MAJOR go back to the owning specialist automatically (at most 2 review rounds, counted apart from the QA rejection cap; a still-blocked round 2 stops and asks you); MINOR and DOUBT go to the PR. A docs-only diff (everything under `cards/` or `docs/`) skips it. The draft PR opens with a "Risk summary" (what changed, risk areas, suggested depth: deep for `critical: true`, a migration, infra or secrets) and a "Code review" section, so you read those instead of the whole diff — the depth rule and the 1-in-5 calibration are in `docs/story-card-contract.md` §9. **Ready is not approval:** merge only after reading that section and, if you have one, the CI review. The optional CI reviewer, run by GitHub after you mark the PR ready, stays a second opinion whose catches are worth measuring against the gate (`review_escaped` in the session log), not the primary gate. It stays read-only and the pipeline never writes the review inbox: a job that commits after ready, or to `main`, would bypass the merge gate (and a `GITHUB_TOKEN` commit doesn't even trigger the main-push alarm). Its findings are captured locally instead, at the next session start, and only from comments posted by an allowed author (default `github-actions`, the login of the workflow's `GITHUB_TOKEN`; `--ci-author` or `REVIEW_INBOX_CI_AUTHORS` to change it): a `CI review:` comment from anyone else is ignored with a warning, since its findings would otherwise be forged by any commenter and then read by later agent sessions (any workflow commenting with `GITHUB_TOKEN` shares that login, acceptable because adding a workflow needs write access). To be captured, its PR comment must follow the contract in `docs/story-card-contract.md` §9.1 (first line `CI review:`, then `FINDINGS: blocker=<n> major=<n> minor=<n> doubt=<n>`, then `- [SEVERITY] <file:line> — <problem> — <why> — <fix>` lines; never quote a secret, token or personal data value in a finding, cite only `file:line` and the kind of data). **Review inbox:** findings that trigger no rework — the local MINOR and DOUBT, every CI finding, and the pipeline gaps that the human-invoked `/assess-pipeline` finds (source `baseline`: MAJOR for a `core` gap, MINOR for a `recommended` one) — go to `REVIEW_INBOX.md` through `scripts/review-inbox.py` (the only writer of its item lines; the session passes the reviewer's block verbatim and a warning flags counts that don't match; a round-1 MINOR that round 2 reports `[RESOLVED]` is not captured; a repeated finding is marked, the signal for a lint rule or a test). Agents capture, you decide: triage at the end of each release, or earlier when `python3 scripts/review-inbox.py status` (also printed by `scripts/cards-status.py`) says `triage due` (more than 10 open items, or any repeated one); budget about 1 tech-debt card per 4–5 product cards; every item ends `promoted: <CARD-ID>`, `discarded: <reason>` or `merged: RI-NNN`, and you can ask `product-analyst` to draft the card from an item. Contract and cadence: `docs/story-card-contract.md` §9.1. The layer boundaries the reviewer checks by eye can be enforced by lint: [`docs/examples/eslint/`](docs/examples/eslint/).

On an `agent/*` branch the `/orchestrate` session pushes that branch and opens a **draft** PR into `main`; nothing else is pushed, and no agent marks a PR ready, approves or merges it, in any invocation form — the merge is your gate. See [Guardrails](#-guardrails).

Only the main session delegates: no agent file lists the `Agent` tool (`scripts/check-agent-refs.sh` fails if one does). Every specialist works within its own lane and reports back to the session running `/orchestrate`.

**Why a skill and not a subagent:** the coordinator used to be a subagent of its own. A subagent can't stop at a gate and wait for your answer — it runs to completion and returns once — it receives a reconstructed context instead of the conversation, and it costs one more context window. The main session can ask you at every gate (readiness `CONCERNS`, a second QA rejection, significant architectural impact) and already has the context. The orchestration rules live in `.claude/skills/orchestrate/`: a short `SKILL.md` plus reference files read only at the step that needs them.

**Migrating from the subagent design:** the orchestrator-architect agent file was removed; `install.sh` deletes `.claude/agents/orchestrator-architect.md` from a project it updates. Run `/orchestrate <card-id or request>` where you used to mention that agent. Session-log entries from before the change keep their orchestrator line under `agents` as history.

## 👥 Agent Roster (`.claude/agents/`)

| Agent | Color | Focus |
|---|---|---|
| `product-analyst` | 🩷 pink | Writes `PRD.md` from a `PRODUCT_BRIEF.md` (stopping for your approval), and turns a PRD or ambiguous request into `BACKLOG.md` — epics, user stories, acceptance criteria, each traced to a requirement ID. |
| `solutions-architect` | 🟣 purple | Designs the reference architecture (`ARCHITECTURE.md`) for a new project; assesses structural/architectural impact before implementation; audits the codebase for architecture/performance/**application-level** security. Runs on Opus — the judgment-heavy half of what used to be one agent (see [Model per agent](#model-per-agent-cost-vs-quality)). |
| `solutions-architect-deep` | 🟣 purple | Identical to `solutions-architect` — same responsibilities, same rules, reads that file at runtime instead of repeating it — but on Fable. Only invoked when the user explicitly asks an audit to go exceptionally deep; never a default. |
| `codebase-cartographer` | 🟣 purple | Descriptive, mechanical codebase mapping: drafts `CONTEXT.md` when onboarding an existing codebase, and produces system diagrams. No judgment calls — that's `solutions-architect`, its architecture-adjacent sibling (same color, on purpose). Runs on Haiku — mechanical description doesn't need Sonnet's cost tier either. |
| `backend-architect` | 🟢 green | RESTful/GraphQL APIs, Clean Architecture, ACID transactions, OWASP security. |
| `frontend-engineer` | 🔵 blue | React/Angular in strict TypeScript, Core Web Vitals, resilient UI states. |
| `ui-ux-design-system` | 🩵 cyan | Design tokens, WCAG AA accessibility, stable `data-testid` selectors; translates a visual reference or a qualitative style brief into an implementable spec. |
| `data-telemetry-architect` | 🟠 orange | SQL/NoSQL schema design, JSON structured logging, alerting thresholds, LGPD/GDPR compliance — infrastructure-adjacent, same color as `devops-secops-engineer`. |
| `devops-secops-engineer` | 🟠 orange | Multi-stage Docker, a CI/CD pipeline built to the [pipeline baseline](docs/pipeline-baseline.md) only when a card asks (never on its own), otherwise compatibility with the existing one, release/rollback/feature-flag strategy, **dependency/infra** security, and hands-on help resolving git merge/rebase conflicts. |
| `product-qa-reviewer` | 🟡 yellow | Readiness check (Definition of Ready) before analyzed work is implemented; test suite execution, each acceptance criterion, test-quality audits (incl. mutation testing), scope and over-engineering against the card, Definition of Done. No general code review. |
| `code-reviewer` | 🔴 red | Independent, read-only review of the whole card diff, once per story card: correctness, security, secrets/PII, ADR and `CLAUDE.md` violations, layer violations, maintainability. Findings ranked BLOCKER/MAJOR/MINOR/DOUBT; BLOCKER and MAJOR go back for rework. Runs on Opus, never sees `PLAN.md` or QA verdicts, has no Write/Edit/Agent tool. |
| `deep-research-technologist` | 🩵 cyan | Researches external technology (compares libraries/frameworks, evaluates a migration, verifies a claim about a tool/service) by fetching and citing primary sources — not this codebase's own code, that's `solutions-architect`'s lane. Only invoked when the user explicitly asks for outside research. Runs on Sonnet. |
| `deep-research-technologist-fable` | 🩵 cyan | Identical to `deep-research-technologist` — reads that file at runtime instead of repeating it — but on Fable. Only invoked when the user explicitly asks the research to go exceptionally deep; never a default. |

There are 13 agents and only 9 colors, so colors are shared by functional proximity: purple for architecture (`solutions-architect`, its `-deep` variant, `codebase-cartographer`), orange for infrastructure/operations (`devops-secops-engineer`, `data-telemetry-architect`), cyan for turning a qualitative ask into something concrete (`ui-ux-design-system` and both research agents).

Each file's `description` field is written so Claude Code can also route work to the right specialist automatically, even without going through `/orchestrate` — see each agent's `.md` file for its full responsibilities and rules.

## ✅ What the Agents Can Handle

| Type of request | Path | Example |
|---|---|---|
| Simple, scoped change | Direct | "Implement a validation on the 'name' field." |
| Multi-step feature, still clearly scoped | Direct | "Implement a password reset flow." |
| PRD / multi-feature spec | Analysis, readiness-gated | "Here's the PRD for the referral program." |
| Vague product idea (no brief, PRD, or spec) | Discovery (`/discovery` skill), then PRD, then Analysis | "I want to build something to help clinics with no-shows." |
| Open-ended improvement, no stated problem or outcome | Discovery (`/discovery` skill) | "The checkout feels clunky, can we improve it?" |
| New project from scratch (no code yet) | Analysis + reference architecture, readiness-gated | "Let's build an appointment-booking app for clinics." |
| Screen from an image, Figma, or Lovable | Direct (design-first) | "Implement this screen (image attached)." |
| Qualitative style change, no reference | Direct (design-first) | "Make screen 'A' feel more executive." |
| Architecture/performance/security audit | Diagnostic (read-only) | "What architectural improvements would you recommend?" |
| System diagram | Diagnostic (read-only) | "Draw the current system architecture." |
| Onboarding into an existing codebase | Onboarding check (before triage) | "Let's start using this on the existing app." |
| Opening a PR | Session end on `agent/*` | Automatic: after the code review, the branch is pushed and a draft PR opened with a risk summary and the review; you read them, mark it ready and merge |
| Code review gate (BLOCKER/MAJOR sent back, max 2 rounds, docs-only skipped) | Delivery step of paths A and B | Automatic after every task card has a QA verdict |
| Review inbox (MINOR/DOUBT and CI findings kept until you triage them) | Delivery step (`add-local`) and session start (`capture-ci`) | Automatic capture; you triage at the end of a release or when `status` says `triage due` |
| Request citing a story card | Direct (A) if the card is valid; stops on open questions or a missing card (the card branch guard already blocks it before the session) | "Implement CAT-002." |
| Legacy codebase review (understand + modernize/optimize/test/security) | Onboarding, then Diagnostic (multi-specialist) | "I inherited this repo — what should we improve?" |
| Test-quality audit (is test coverage actually meaningful?) | Diagnostic (read-only) | "How good are our tests on the payment module, really?" |
| Explicit "read-only, don't implement" instruction | Diagnostic (read-only), override is absolute | "Verify the last fix, read-only — don't implement, don't delegate to sub-agents." |
| External technology research (not this codebase's own code) | Diagnostic (read-only) | "Compare Redis and Memcached for our caching layer." |
| Explicit "go exceptionally deep" on an audit or research request | Diagnostic (read-only), Fable-tier variant, opt-in only | "I need an extremely thorough, deep audit of our architecture and security." |

This table is a summary of [`SCENARIOS.md`](SCENARIOS.md), the canonical checklist of behaviors the agent suite must keep covering. It's a **manual regression checklist**, not automated tests — this repo has no application code of its own, so a scenario here only verifies *routing* (which agents get called, in what order), not implementation quality.

**Whenever you edit an agent's `description`/rules or the `/orchestrate` skill's triage logic**, dry-run `SCENARIOS.md` before committing, in a fresh session:

```
/orchestrate Without actually doing the work, walk through SCENARIOS.md
and tell me, for each scenario, which agents you'd invoke and in what
order. Flag any that don't match the "Expected path" column.
```

If a change adds a new capability worth remembering, add it as a new scenario there first, then reflect it in the table above.

## 🛡 Guardrails

Everything that lands on `main` stays **human-only**. Agents may make checkpoint commits on a branch you created, and the `/orchestrate` session may push that branch and open a draft PR from it — nothing else leaves your machine:

- **`.claude/settings.json`** sets `permissions.deny` on `git checkout`, `git switch`, `git merge`, `git rebase`, `gh pr ready`, `gh pr merge`, and `gh release create`. A deny rule blocks the command outright, in every permission mode — there's no prompt to click through. It only matches the literal text, though, so the `PreToolUse` hook `.claude/hooks/git-guard.sh` blocks the same commands in the forms it misses: global options (`git -C . checkout`, `git -c k=v merge`), `cd` earlier in the chain, `bash -c`/`eval`/`$( )`, a full path to `git`/`gh`, `gh pr -R o/r merge`.
- **Push of the card's branch only:** `git push` has no deny entry — it would block the allowed form too — so the hook alone guards it. The `/orchestrate` session (never a subagent: the hook reads the `agent_id` Claude Code adds inside one) may run exactly `git push [-u|--set-upstream] origin <current branch>` on an `agent/*` branch. Every other push is human-only: another branch or remote, `main`, `HEAD`, a refspec with `:` or `+`, and any other option (`--force`, `--force-with-lease`, `--delete`, `--all`, `--mirror`, `--tags`, `--no-verify`, ...) or `git -c`. `install.sh` removes the old `Bash(git push *)` deny from projects that have it.
- **Draft PR only, into `main`:** `gh pr create` has no deny entry either, for the same reason. The hook lets the `/orchestrate` session run it only with `--draft` (`-d`; `--draft=false` doesn't count) and `--base main` (`-B main`), from the current `agent/*` branch; `--web`, a `--head` other than the current branch and `-R`/`--repo`/`--hostname` are blocked. `gh pr ready`, `gh pr merge` and `gh pr review --approve` stay human-only — marking the PR ready (which is what triggers automatic reviewers, if you have any) and merging are your gate. `install.sh` removes the old `Bash(gh pr create *)` deny.
- **Git pre-push hook — every push from this clone, whoever runs it:** `install.sh` installs `scripts/git-hooks/pre-push` as `.git/hooks/pre-push`. Git runs it before any push, so it also covers what git-guard can't see (a script, an alias, another language calling git) and pushes you make yourself. It refuses any push that updates or deletes `main` — and the remote's default branch, when `refs/remotes/origin/HEAD` names another one — and runs [gitleaks](https://github.com/gitleaks/gitleaks) over exactly the commits being sent (`gitleaks git --log-opts=<range>`: `<remote>..<local>`, or for a new branch the commits the remote doesn't have), refusing the push on a finding, on a scan error, or when gitleaks isn't installed (`brew install gitleaks`, or see its README). It validates the range with `git rev-list` first, because gitleaks exits 0 on a range it can't read. A `.gitleaks.toml` at the repository root is honored. `install.sh` never overwrites a pre-push hook your project already has, and skips the install when `core.hooksPath` is set (husky and similar) — in both cases it warns, and you can call `scripts/git-hooks/pre-push` from your own hook. `git push --no-verify` skips it; git-guard blocks that flag for agents.
- **CI alarm — detection, copy it in yourself:** the template installs no CI, so the alarm ships as an example, [`docs/examples/workflows/main-push-alarm.yml`](docs/examples/workflows/main-push-alarm.yml). On every push to `main` it asks GitHub's API which pull requests contain the new head commit (`GET /repos/{owner}/{repo}/commits/{sha}/pulls`) and fails unless one of them is merged into `main` (it retries for a minute, since the association can lag the merge); deleting `main` fails too. It only reads (`contents: read`, `pull-requests: read`) and uses no third-party action. To use it:
  ```bash
  mkdir -p .github/workflows
  cp docs/examples/workflows/main-push-alarm.yml .github/workflows/
  ```
  Commit it through a pull request like any change, and make sure failed workflow runs notify someone (GitHub's notification settings, or your CI alerts). It catches what the local layers can't stop — a push from another clone, the web editor, `--no-verify` — after the fact; it doesn't undo the push. The hook also keeps human-only `git pull`, `worktree add`, `git commit-tree`, `git update-ref`, a writing `git symbolic-ref`, `branch -f/-d/-D/-m/-M/-c/-C`, `gh repo sync` and `gh api` with a write method; reading forms (`git branch`, `gh api repos/o/r`) stay allowed.
- **Checkpoint commits on `agent/*` only:** create an `agent/<name>` branch yourself and agents can `git commit` there, so a card that goes wrong can be rolled back. The `PreToolUse` hook `.claude/hooks/git-guard.sh` blocks `git commit` — and `git cherry-pick`, `revert`, `am`, `reset --hard/--soft/--keep/--merge` — on any other branch, on a detached HEAD or outside a repository, and blocks `--amend`, `--no-verify`/`-n` and `-c core.hooksPath` on every branch. A deny rule can't do this: it matches command text and doesn't know the current branch.
- **Terraform / OpenTofu — agents plan, you apply:** the same hook makes human-only, for `terraform` and `tofu` in any form it parses (`terraform -chdir=infra apply`, `bash -c "tofu destroy"`), every command that changes real resources or state — `apply`, `destroy`, `import`, `refresh`, `taint`/`untaint`, `terraform force-unlock`, `test`, writing `state` subcommands, `workspace new/delete/select`, `init -migrate-state/-force-copy` — plus the reads that print state secrets in plain text (`state pull`, `output -json/-raw`, `show -json`). `init`, `plan` (including `plan -destroy`), `validate`, `fmt`, masked `show`/`output`, `state list/show` and `workspace list/show` stay allowed. Provider CLIs (`vercel`, `neonctl`, ...), terragrunt and scripts that call terraform indirectly are not covered.
- **Delegation guard — the main session coordinates, it doesn't implement:** an A/B run showed `/orchestrate` implementing a card by itself in the main session — no `PLAN.md`, no specialists, no `product-qa-reviewer` — although the skill said to delegate, so a written rule wasn't enough. The `PreToolUse` hook `.claude/hooks/delegation-guard.sh` (Edit, Write, MultiEdit, NotebookEdit) blocks the main session, on an `agent/*` branch, from writing anything in the repository except `PLAN.md`, `SESSION_LOG.md`, `REVIEW_INBOX.md`, `CONTEXT.md`, `BACKLOG.md` and the frontmatter of an existing card in `cards/`; the message tells it to delegate the task card. It tells the two apart by the `agent_id` field Claude Code adds to a hook's input only inside a subagent ([hooks reference, "Hook locations"](https://code.claude.com/docs/en/hooks)), so specialists write as before; outside `agent/*` nothing changes. On `agent/*` it fails closed: input it can't interpret, or a card edit it can't simulate, is blocked. **Known limitation:** it doesn't see Bash — the main session can still write through the shell (`echo >`, `tee`, `cp`, ...); only in-place edits (`sed -i`, `perl -pi`) are blocked, by git-guard. The skill forbids the rest in words, and `outcome: done-unreviewed` in the session metrics makes a card delivered without QA review visible.
- **Card branch guard — card work starts on its own branch:** the `UserPromptSubmit` hook `.claude/hooks/card-branch-guard.sh` blocks a prompt that starts with `/orchestrate <CARD-ID>` (e.g. `CAT-002`, `INFRA-001-b2`) unless the current branch is `agent/<CARD-ID>`, before the model sees it. The message shows the plain git commands to fix it (`git switch main && git pull --ff-only && git switch -c agent/<CARD-ID>`, or `git switch agent/<CARD-ID>` if it exists). On the right branch it then blocks a card that is not ready to start, before a session (and its tokens) is spent: the card file is missing or its status is `done`/`blocked`; it has open questions (any non-empty line under `## Open questions` that is not a checked `- [x]`, quoted in the message) or a dependency that is not `done` (the "Not ready" rules of `scripts/cards-status.py`); or the last `SESSION_LOG.md` entry for the card has an outcome starting `blocked-` (e.g. `blocked-on-human-decision`) and no commit touched the card file after the commit that added that entry (decisions count only once committed; an entry not committed yet is compared by heading time with the card's last commit time). The message names the reason and tells you to edit and commit the card, then start a fresh session. The readiness check needs `yaml`, so the hook runs on `"$CLAUDE_PROJECT_DIR"/.venv/bin/python` (else this repo's `.venv`, else `python3`); if it cannot run, the prompt is allowed and a `systemMessage` warning shows why. Any other prompt, including `/orchestrate` with free text, passes; input it can't parse, or a folder outside git, passes too. Remaining risk: it guards your own prompt, not a session started another way, and the session's own start checks stay as the second line.
- **[`CLAUDE.md`](CLAUDE.md)** reinforces this behaviorally: agents run `git diff` (read-only, always fine), present a summary and a drafted commit message, and hand you the exact commands to run yourself.

**Defense in depth, not a security boundary:** the deny patterns and the hook catch a cooperative agent's mistakes in the common command forms (the hook's header lists what it doesn't recognize, such as scripts, aliases and other languages calling git). They aren't a wall against a determined adversary.

#### What keeps `main` safe, layer by layer

The agent may push its card branch, so the human gate is the merge into `main`. None of these layers depends on GitHub branch protection, so they work on any repository and any plan, private or public:

| Layer | Runs | Covers | Doesn't cover |
| --- | --- | --- | --- |
| **git-guard** (`.claude/hooks/git-guard.sh`, Claude Code `PreToolUse`) | Before each Bash command an agent runs, in this clone | Every push but `git push [-u] origin <current agent/* branch>` from the main session; any PR that isn't a draft into `main` from that branch; `gh pr ready`/`merge`/`review --approve`; `--no-verify` and `git -c`; in-place stream edits (`sed -i`, `sed --in-place`, `perl -i`/`-pi`, `CLAUDE.md` §2), for every agent on every branch; in every command form it parses (`-C`, `cd`, `bash -c`, `eval`, `$( )`, full paths) | Scripts, aliases, other languages calling git or the GitHub API (`curl`, a Python client); anything a human runs |
| **pre-push hook** (`scripts/git-hooks/pre-push` in `.git/hooks`) | In git, before every push from this clone — agent or human, direct or indirect | Any push that updates or deletes `main` (or the remote's default branch); secrets in the commits being sent (gitleaks), refusing when gitleaks is missing or fails | `git push --no-verify` by a human; clones where it isn't installed (another machine, `core.hooksPath` setups — `install.sh` warns); changes that don't go through `git push` (web editor, API) |
| **CI alarm** (`docs/examples/workflows/main-push-alarm.yml`, copied into `.github/workflows/`) | On GitHub, after every push to `main` | Any change to `main` that didn't come from a merged pull request, wherever it came from — another clone, `--no-verify`, the web editor, the API | Prevention: it fails a workflow run after the fact, and only helps if you copied it in and someone is notified |
| **GitHub branch protection / rulesets** (optional reinforcement) | On GitHub, server-side, before the push is accepted | Requiring a pull request (and reviews, status checks) for `main`; blocking force pushes and deletion — for every clone and every person | Not relied on here: whether you can enable it depends on your plan and the repository's visibility. Turn it on where you can |

**What's left without GitHub's protection:** a push to `main` made from outside this clone — another machine, a clone without the hook, the web editor, a script with a token — or a human's `git push --no-verify` is not stopped; the CI alarm only reports it afterwards. The same goes for anything an agent does with the repository's credentials outside the forms git-guard parses (a raw API call). For one person working with agents in one clone, the three local and CI layers cover the realistic mistakes. **In a team**, with many clones and people pushing, those gaps are everyday paths, so server-side protection of `main` becomes important again: enable a branch protection rule or ruleset requiring a pull request wherever your plan allows it, and keep the alarm as the backstop where it doesn't.

**Why `deny` instead of `ask`:** an earlier `ask` design (approve in chat, then a sub-agent executes) failed in real use: a sub-agent runs to completion and can't wait for your reply — even when you mention it by name mid-session, it's still a sub-agent invocation, not a main session that can pause — so only a mechanical `deny` guarantees consent, however the agent was invoked. (This rationale used to live in `CLAUDE.md` §1; the rule itself still does.) The tradeoff: checkout, switch, merge, rebase, every push but the card branch's, every `gh` PR command but opening its draft, and releases — and every commit outside `agent/*` — are yours to run.

### Branching, pull requests, and merge conflicts

Branch strategy is a standing decision, not a per-request one: the first time any request reaches implementation, `/orchestrate` asks once — feature/fix branch + PR by default, direct on the current branch, or something conditional — and records the answer in `CONTEXT.md` §6. Every request after that follows it silently, no re-asking. When the recorded strategy calls for a branch, it proposes a `feature/<slug>` or `fix/<slug>` name and, once code is ready, hands you a copy-pasteable block: the branch command, the commit (with a drafted Conventional Commits message), the push, and — only if you separately ask for a PR — a `gh pr create --draft` with a drafted title/description. You run all of it yourself. Card work on an `agent/<card-id>` branch is the exception: there the session pushes the branch and opens the draft PR itself (see the card-driven workflow below), and marking it ready and merging stay yours. If you get stuck on a merge/rebase conflict, `devops-secops-engineer` can help: it reads both sides and edits the conflicting files to resolve the markers, but it doesn't run `git add`/`commit`/`merge`/`rebase` itself either — you finish with the commands it gives you.

### Model per agent (cost vs. quality)

All agents run on the Sonnet tier except `solutions-architect` and `code-reviewer`, which run on Opus (the reviewer on purpose: a different model than the Sonnet authors reduces shared blind spots). The reasoning: `solutions-architect` makes the highest-stakes calls in the suite (a missed architectural risk can slip through silently, since it only escalates to you when *it* judges the impact significant) and is invoked far less often than the tactical agents — so the extra cost applies to a small slice of total usage. Orchestration has no `model:` of its own: `/orchestrate` runs on whatever model your session uses, and the session log records it (`design: orchestration-skill-v3 (session: <model>)`, plus `model=` on each `agents` line), read from the transcripts by `scripts/session-tokens.py --log`, so runs stay comparable. The design identifier is defined once, `DESIGN` in that script. It runs on every request, so Sonnet is the sensible session default for it.

Onboarding (`CONTEXT.md` drafting) and diagrams are mechanical, so they live in `codebase-cartographer` on Haiku instead of paying Opus rates — a subagent has one `model:` per file, so splitting by stakes was the only way. The same logic splits security: application/architecture-level to `solutions-architect`, dependency/infra to `devops-secops-engineer`.

**A fourth tier, Fable, exists above Opus** — Anthropic's own guidance positions it for "demanding reasoning and long-horizon agentic work," recommended only once evals on Opus at its highest effort still fall short. It's also the slowest and most expensive tier. Two agents, `solutions-architect-deep` and `deep-research-technologist-fable`, exist purely to put that tier behind an explicit ask: each is a thin file whose only job is to read its base agent's `.md` file at runtime and follow it exactly, so the "deep" variant can never drift out of sync with the agent it mirrors — the two just run on different models. `/orchestrate` only ever selects one when the user's own wording asks for exceptional depth (see `SCENARIOS.md` #14-15); it never appears in the automatic diagnostic fan-out. This is deliberate: Fable is built for exactly the kind of multi-hour unattended session the ["batch scope" rule](#runaway-loops-and-unverified-claims) otherwise tries to bound, so it stays rare and opt-in rather than a default upgrade path. Claude Code now lets Claude pick the model per subagent call (a per-invocation `model` parameter that takes precedence over the agent file's `model:` — see [Choose a model](https://code.claude.com/docs/en/sub-agents#choose-a-model)), so folding the deep/Fable variants into that parameter is a pending decision.

Every agent's `model:` is a tier alias (`sonnet`, `opus`, `haiku`, `fable`, or `inherit`), never a full model ID, so no subagent breaks when a model generation is retired; `scripts/check-agent-refs.sh` fails on a pinned ID. The trade-off: an alias always follows the newest generation of its tier, so agent behavior can shift when a new model ships. A project that needs reproducibility can pin full IDs deliberately, knowing the check will require an explicit entry in its `PINNED_MODEL_EXCEPTIONS` list.

### Runaway loops and unverified claims

Two failure modes worth guarding against explicitly: an agent grinding on a task without converging (burning tokens), and an agent asserting something is done/working without having actually checked.

- **`maxTurns` per agent** (in each `.claude/agents/*.md`): caps how many turns a single sub-agent invocation can take. When it's hit, Claude Code returns the output marked as partial instead of erroring, and `/orchestrate` is instructed to resume it once with a focused ask — if it's still not done after that, it stops and tells you what's unfinished instead of presenting partial work as complete. Values are a starting point (30 for the implementation-heavy agents, 20-25 for analysis/review agents) — tune them once you see real usage. The orchestration itself runs in your session, which you can interrupt at any time. Requires Claude Code v2.1.246+ for the partial-output marking.
- **Capped rejection loop:** if `product-qa-reviewer` rejects a delivery twice on the same story without resolving it, `/orchestrate` stops retrying, summarizes what was tried, and asks you how to proceed — instead of cycling indefinitely.
- **Evidence over assertion** (`CLAUDE.md` §6): no agent may report a test as passing, a build as working, or a migration as applied without having actually run the command and relaying its real output. `product-qa-reviewer` specifically re-runs the test suite itself rather than trusting another agent's summary.

None of this is a hallucination *detector* — Claude Code doesn't have one. It's a combination of hard caps (`maxTurns`) and behavioral rules that make ungrounded claims and endless loops easier to catch before they reach your `git diff`.

### Why some orchestration rules exist

`.claude/skills/orchestrate/` is kept as instructions only; the reasons behind its less obvious rules live here, so the model doesn't pay for the history on every request.

- **Read-only override, re-checked before every write:** told to run a read-only post-fix verification and explicitly not to implement or delegate, an earlier version rewrote `PLAN.md` into a multi-task plan and executed three of its tasks anyway (uncommitted, but unauthorized). Unlike the git commands, this can't be blocked mechanically, so the rule is a re-read before every write, not a one-time check (`SCENARIOS.md` #12).
- **Batches are a count, not a judgment:** every sub-agent call draws on the account's session/usage quota — a fixed-window rate limit, separate from the context window. A run that fans out to several heavy specialists back-to-back can exhaust it mid-flight and leave work half-done and uncommitted, which is worse than pausing on purpose. Blind runs split the same request inconsistently while the rule mixed "independent epics" with "3+ specialists," so it's now purely a count (`SCENARIOS.md` #24).
- **Outside research and deep variants are explicit-only:** the research and Fable-tier agents are slower and costlier, and Fable is built for exactly the long unattended runs the batch rule bounds. Blind runs showed the orchestration upgrading ordinary design questions to research on its own judgment, so it now needs the user's wording (`SCENARIOS.md` #15).
- **Routing triggers live in the orchestration, not only in agent descriptions:** several blind-run failures (security fan-out, research, screens without a frontend card, logging) came from a condition written in a specialist's own description but missing from the orchestration, which is the one deciding. Each trigger now has one home: which cards a request needs is in `.claude/skills/orchestrate/reference/planning.md` §2; the card format in §1 of that file.

### Mechanical quality gate

Everything above is either a hard cap on turns or a behavioral rule — an agent is *instructed* to show evidence, but nothing stops it from being wrong in good faith. [Claude Code hooks](https://code.claude.com/docs/en/hooks) close that gap: a hook runs in Claude Code's own runtime, not the model's judgment, and can genuinely block a tool call.

**This template installs no CI/CD pipeline by itself** — CI is the gate before merge, and it is created only when a card asks for it, following the [pipeline baseline](#pipeline-baseline). It ships `.claude/hooks/test-gate.sh` (runs `.claude/hooks/run-tests.sh`, which auto-detects `npm test`/`pytest`/`go test`, and exits 2 on failure), but **unregistered, and it stays that way**: on `git commit` it would block the `wip` checkpoints that exist to save red-test work, and on `git push` it would never fire, since agents can't push and Claude Code hooks don't run in your terminal. The quality gate for agent work is `product-qa-reviewer`'s approval of each card.

**Session log check.** `scripts/check-session-log.py` turns the human-only parts of `SESSION_LOG.md` into a check. `--session` judges the latest entry only and is run by the `/orchestrate` session before its end checkpoint (`post_delivery_fixes`, `review_escaped` and every `Human proof:` value must read exactly `human:`; `pending-platform-proof` needs a `Human proof: AC-<n> — human:` line; the `Metrics:` block must be complete). Without the flag it checks the format of every entry and never fails on a value a human filled in later, with entries from before design `orchestration-skill-v3` checked leniently, and the `tdd` field required from design `orchestration-skill-v4` on (the design that added the red step), so a project that wants it in CI adds one step to its `cards` job: `python3 scripts/check-session-log.py` (no argument reads `SESSION_LOG.md`; exit 1 on a problem, 2 when the file is missing).

### Pipeline baseline

[`docs/pipeline-baseline.md`](docs/pipeline-baseline.md) holds stack-agnostic principles for CI/CD, each with a stable ID `PIPE-<AREA>-NN` (areas: `GATE`, `WFSEC`, `IAC`, `DEPLOY`, `REVIEW`, `MAIN`, `OBS`, `COST`) and a level, the way the NFR baseline holds product requirements:
- **`core`** — security; applies to any project whose CI uses secrets (no `pull_request_target`, least-privilege `permissions`, `persist-credentials: false`, secret-using jobs skipped for drafts and forks, a timeout on every job, plan output without values, apply human-only, a pinned and checksum-verified secret scanner). A deviation needs a human decision recorded in `CONTEXT.md` §6; `code-reviewer` treats a violation in a workflow or IaC diff as a BLOCKER.
- **`recommended`** — good practice at low cost; a violation is at most MAJOR.
- **`optional`** — depends on context (branch protection on a paid plan, a CI reviewer, per-PR preview databases).

A card that asks for a pipeline change lists the principles it applies in the optional frontmatter field `pipeline: [PIPE-...]` (not `nfr`, which is for product requirements); `scripts/lint-cards.py` rejects an ID the baseline doesn't define. `devops-secops-engineer` creates or changes a pipeline only for such a card, follows the baseline and the [reference workflows](docs/examples/workflows/) (`ci.yml` — a Node.js example —, `claude-review.yml`, `terraform.yml` — validate and plan only —, `uptime.yml`, `main-push-alarm.yml`) and cites the IDs it applied. The workflows are examples to copy and adapt; `install.sh` copies them into `docs/examples/workflows/` like the baseline (template-owned, always overwritten); the template's tests check each one against every `core` rule that can be read from the YAML, so an example that breaks one fails the suite.

**New project — a suggested R0 backlog.** [`examples/cards/r0/`](examples/cards/r0/) holds 12 generic `INFRA` cards generalized from a real project's first release: the stack ADR, an app skeleton with local quality gates, CI gates, secret and dependency scanning, an optional AI reviewer in CI, an IaC foundation with plan in CI, repository settings as code, protected staging and previews, migrations in the deploy, error tracking and an uptime probe, layer-boundary lint, and branch protection with the main-push alarm. Each lists the `PIPE-` IDs it applies, names no vendor as a requirement (the stack is whatever ADR 0001 records) and ends its `## Notes` with a `Prune if: ...` line — no database, no migrations card. Copy them with `./scripts/install.sh --with-r0 /path/to/project` (only into a `cards/` that holds no card yet), or answer `y` when `install.sh` asks on a terminal; `--without-r0` never copies and never asks, and without a terminal the script copies nothing and prints a hint. Then prune, lint (`scripts/lint-cards.py`) and commit them like any card.

**Existing project — an on-demand assessment.** Nothing runs on its own. `python3 scripts/check-pipeline.py` reports, one line per violation as `file:line: PIPE-ID: problem` (`--json` for tools), every `core` rule that can be read from `.github/workflows/*.yml`; it exits 0 whatever it finds, since it reports and never blocks, and also when it finds no workflow at all. A CI gate built on it must pass `--require-workflows` (no workflow found becomes an error, exit 1), otherwise a wrong path passes vacuously; the baseline says how (`docs/pipeline-baseline.md`, adopting the baseline). The `/assess-pipeline` skill, which only you can invoke, runs it and then assesses every other principle from the repository (workflows, IaC, scripts, `CONTEXT.md`, ADRs): `met`, `gap`, `unknown` or `not applicable`, with `file:line` evidence and a one-line effort (a card of size S or M), printed as a table by level. A deviation you recorded in `CONTEXT.md` §6 counts as `met (by decision)`, not a gap. Gaps go to `REVIEW_INBOX.md` through `scripts/review-inbox.py` with the source `baseline`: a `core` gap as MAJOR, a `recommended` gap as MINOR (`optional` gaps appear only in the table, and BLOCKER is never used); running it again adds nothing new. It never creates a card and never changes a workflow: the gaps are suggestions, and triage decides what becomes a card.

### Release, rollback, and alerting

`devops-secops-engineer` also owns release/rollback/feature-flag strategy (`CONTEXT.md` §7), and `data-telemetry-architect` defines alert thresholds on top of the structured logs it already emits, not just the logs themselves (`CONTEXT.md` §8) — a log nobody is paged on doesn't catch an incident. Both follow the same "ask once, record the answer, never re-litigate" principle — stated once in [`CLAUDE.md`](CLAUDE.md) §7 so it isn't re-explained in every agent that uses it. The same split applies to `CONTEXT.md` §4: `backend-architect` owns Database Rules (ID strategy, soft-delete), `devops-secops-engineer` owns Storage Rules — except when `codebase-cartographer` is onboarding an existing codebase, where it fills §4 in by describing what the code already does, since that's an observable fact rather than a decision to ask about.

### Onboarding an existing codebase

If you point this template at a project that already has code and no `CONTEXT.md`, `/orchestrate` notices before triaging anything and has `codebase-cartographer` scan the codebase to draft `CONTEXT.md` itself (stack, folder structure, scripts) — you fill in the product/business sections (§1), which can't be inferred from code. This is a descriptive task, not a judgment call, so it's handled by the cheaper of the two architecture-adjacent agents rather than `solutions-architect`.

## 📁 Repository Structure

```text
claude-agents-template/
├── .claude/
│   ├── agents/                          # 13 specialist sub-agents (see Agent Roster)
│   ├── skills/
│   │   ├── orchestrate/                 # /orchestrate: triage, gates, PLAN.md, delegation, checkpoints, metrics
│   │   │   ├── SKILL.md                 # Short entry point, read on invocation
│   │   │   └── reference/               # Per-step detail, read only when that step is reached
│   │   ├── discovery/SKILL.md           # /discovery: product discovery conversation → PRODUCT_BRIEF.md
│   │   └── assess-pipeline/SKILL.md     # /assess-pipeline (human-invoked): existing pipeline vs. the baseline → gaps in REVIEW_INBOX.md
│   ├── hooks/
│   │   ├── git-guard.sh                 # PreToolUse: human-only git/gh in every form; commits only on agent/*
│   │   ├── delegation-guard.sh          # PreToolUse: on agent/*, the main session writes only coordination files
│   │   ├── card-branch-guard.sh         # UserPromptSubmit: /orchestrate <CARD-ID> only on agent/<CARD-ID>, and only for a ready card
│   │   ├── test-gate.sh                 # Unregistered test gate (see Mechanical quality gate)
│   │   └── run-tests.sh                 # Test runner it calls; auto-detects npm/pytest/go
│   └── settings.json                    # deny rules + git-guard, delegation-guard and card-branch-guard registration
├── docs/story-card-contract.md          # Story card format, rules, lifecycle (CLAUDE.md §9)
├── docs/specs/                          # Living spec per capability: TEMPLATE.md (installed) + two example specs for the sample cards (not installed)
├── docs/pipeline-baseline.md            # Pipeline principles PIPE-<AREA>-NN (core / recommended / optional); copied by install.sh
├── docs/examples/workflows/             # Reference workflows to copy and adapt (ci, claude-review, terraform, uptime, main-push alarm); copied by install.sh
├── docs/examples/eslint/                # Example ESLint config enforcing hexagonal layer boundaries
├── schemas/story-card.schema.json       # Card frontmatter schema
├── examples/cards/                      # Sample story cards (fragments: lint with --allow-external-deps, docs/story-card-contract.md §11)
│   └── r0/                              # Suggested R0 backlog (12 generic INFRA cards, each with a "Prune if:" note); install.sh --with-r0
├── scripts/
│   ├── install.sh                       # One-time copy of this template into another project
│   ├── check-agent-refs.sh              # Agent/skill names stay in sync across files
│   ├── lint-cards.py                    # Validates cards against the contract
│   ├── cards-status.py                  # Card status board
│   ├── session-metrics.py               # SESSION_LOG.md Metrics as a table or CSV
│   ├── qa-checkout.sh                   # Clean checkout (git archive + uncommitted work, or --rev <commit>) where QA runs the gates
│   ├── tdd-check.py                     # Mechanical proof of test-first for a card: red checkpoint, order, test-only, fails red / passes HEAD, lock
│   ├── session-tokens.py                # Measured tokens of a session and its subagents, from the transcripts
│   ├── review-inbox.py                  # Only writer of REVIEW_INBOX.md: capture of review findings, triage, status
│   ├── check-pipeline.py                # Core rules of the pipeline baseline read from .github/workflows (file:line, --json); reports, never blocks (--require-workflows for a CI gate)
│   ├── check-session-log.py             # Validates SESSION_LOG.md: --session at the end of a run (human fields stay `human:`), default format check for CI
│   ├── git-hooks/pre-push               # Git pre-push hook: no push to main, gitleaks on the commits sent
│   └── cardlib.py                       # Shared card parsing
├── tests/                               # pytest suite for the scripts and git-guard
├── CLAUDE.md                            # Global engineering rules and guardrails
├── CONTEXT.md.template                  # Per-project context (stack, architecture, scripts)
├── SESSION_LOG.md.template              # Session log entry and Metrics format (CLAUDE.md §10)
├── REVIEW_INBOX.md.template             # Review inbox (findings without rework) and its line format
├── SCENARIOS.md                         # Manual regression checklist for agent routing
├── requirements-dev.txt                 # Card linter and test deps
└── README.md
```

## 🛠 Using This Template in a New Project

### Option A — Git Submodule (keeps updates in sync)

Best when you want a project to automatically be able to pull future changes to the shared agents/guardrails.

```bash
cd my-new-project
git submodule add https://github.com/your-org/claude-agents-template.git .claude
git submodule update --init --recursive
cp .claude/CLAUDE.md CLAUDE.md
cp .claude/CONTEXT.md.template CONTEXT.md
```

`.claude/agents/` and `.claude/settings.json` are already in the right place, since the submodule *is* `.claude/`. Only `CLAUDE.md` and `CONTEXT.md` need copying, because Claude Code reads those from the project root, not from `.claude/`.

To pull future updates into an existing project:

```bash
cd my-new-project
git submodule update --remote .claude
cp .claude/CLAUDE.md CLAUDE.md
```

### Option B — One-time copy via `install.sh` (simplest)

Best for solo projects where you don't need automatic updates — just run the script again whenever you want to re-sync.

```bash
git clone https://github.com/your-org/claude-agents-template.git
./claude-agents-template/scripts/install.sh /path/to/my-new-project
```

Optional flags: `--with-r0` also copies the suggested [R0 backlog](#pipeline-baseline) into `cards/` (only when it holds no card yet; otherwise the script says it skipped and why), and `--without-r0` never copies it and never asks. Using both is a usage error. With neither, the script says nothing when `cards/` already holds a card (a project being synced), asks `Add the suggested R0 cards to cards/? [y/N]` when `cards/` is empty and stdin is a terminal, and never waits when it is not (an agent, a pipe, CI): it copies nothing and prints a one-line hint.

This copies `.claude/` (agents, hooks, skills; `settings.json` is merged, not overwritten), `CLAUDE.md`, the card contract, schema and scripts, `SESSION_LOG.md.template` (template-owned, always overwritten), and `requirements-dev.txt` (warning only if yours differs); it creates `cards/`, `SESSION_LOG.md` and `CONTEXT.md` only if missing, and adds `__pycache__/` to `.gitignore` once. Re-running it is safe.

Either way, the last step is always the same: **fill in `CONTEXT.md`** with the new project's actual stack, folder layout, and scripts — this is what `/orchestrate` reads before planning any work.

## 🔄 Daily Workflow

1. Start `claude` in your project root and describe the work:
   ```
   /orchestrate Implement a password reset flow: generate a
   time-limited token, email it, add a reset screen, and log the attempt.
   ```
2. The skill reads `CONTEXT.md`, writes `PLAN.md`, and delegates to the specialists the request needs, with `product-qa-reviewer` last; then `code-reviewer` reviews the whole diff once, and BLOCKER/MAJOR findings go back to their owners (max 2 rounds).
3. On an `agent/*` branch you created, it makes a checkpoint commit per card that passes; anywhere else it commits nothing. On `agent/*` it then pushes that branch and opens a draft PR into `main`, and the hand-off gives you its URL; anywhere else it shows the `git diff` and a copy-pasteable block of what's left for you: commit, push, and `gh pr create --draft` if you ask for a PR. Agents never mark a PR ready, approve or merge it.

### Card-driven workflow

1. Write a card in `cards/<ID>-<slug>.md` following `docs/story-card-contract.md`.
2. Lint it: `python3 scripts/lint-cards.py cards/` — fix every error before asking for it.
3. Create the branch yourself, open a **fresh** Claude Code session, and run one card per session (context inherited from earlier work skews both cost and decisions):
   ```bash
   git switch -c agent/CAT-002
   ```
   ```
   /orchestrate CAT-002
   ```
   That line alone is the standard way to run a card: everything the run needs — the session protocol, the design recorded in the metrics, the hand-off, the language of the replies — comes from the template, not the prompt. Add text after the card ID only for what belongs to this one run:
   - **An experiment** — e.g. `/orchestrate CAT-002 design: skill-v2-no-readiness` records that design instead of the template's in the metrics, so the runs compare.
   - **An instruction for this card only** — e.g. `/orchestrate CAT-002 the staging API is down today; stub it`.

   If you find yourself typing the same addition on every card, it belongs in the template (`CONTEXT.md`, the skill, or the card contract) instead: repeated instructions are friction and noise in the metrics.

   The skill starts with the session protocol (`.claude/skills/orchestrate/reference/session-protocol.md`): last `SESSION_LOG.md` entry, the local tools listed in `CONTEXT.md` §5 and named by the card (a missing one stops with a question; nothing is installed), linter, `scripts/cards-status.py`, tests — a red linter or suite gets fixed first — and `scripts/review-inbox.py capture-ci`, which reads the CI review of newly merged PRs into `REVIEW_INBOX.md` (no `gh`, or not logged in: a warning, the session goes on). A card with open questions stops with the list; a missing card stops too. A feature or critical card first gets its test task cards, a `RED-OK` and the red checkpoint `test(CAT-002): failing tests for AC-1..AC-5`; each implementation card that passes then ends in a checkpoint like `feat(CAT-002): render category listing`.
4. It ends by the same protocol: card `status:` updated, a `SESSION_LOG.md` entry headed with the local time and offset from `date` (`## 2026-12-21 14:05 -03:00 — CAT-002`) and its `Metrics:` block, checked by `python3 scripts/check-session-log.py --session` (the fields only you fill — `post_delivery_fixes`, `review_escaped`, every `Human proof:` value — must read exactly `human:`; `tdd` is `scripts/tdd-check.py`'s result; a `pending-platform-proof` outcome needs a `Human proof: AC-<n> — human:` line), then one end checkpoint holding both: `wip(...)` if work is unfinished or a card lacks a PASS, `chore(<ID>): close session and log` when every task card has a PASS. Then it pushes `agent/CAT-002` and opens a draft PR into `main` (or updates the one already open): a Conventional Commits title, and a body that starts with a risk summary and the code-review result, then the card's summary, each criterion's status (`PASS` or `PENDING-PLATFORM`) and the pending proof steps (those are proven after the merge and recorded in a closing PR, `docs(<ID>): record platform proof and close the card` — never pushed to the card's branch after ready, which would trigger a second CI review). The hand-off tells you what's next: review the PR on GitHub, read its "Risk summary" and "Code review" sections, mark it ready for review (that's what triggers automatic reviewers, if you have any) and decide the merge — ready is not approval. If the push is refused — the pre-push hook found a secret, or gitleaks isn't installed — the session stops and shows you why instead. (If your project runs commitlint, allow the `wip` type: hooks can't be skipped.)

## 📋 Handling a PRD or a Large/Ambiguous Request

Not every request should go straight to implementation. When you hand `/orchestrate` a PRD, a spec document, or a request that plausibly spans multiple features, it routes through analysis first instead of guessing:

```
/orchestrate Here's the PRD for the referral program
(prd-referral-program.pdf attached). Let's start on this.
```

1. `/orchestrate` triages the request. A PRD like this — multiple features, cross-cutting — triggers the analysis path instead of direct implementation.
2. `product-analyst` reads the PRD and writes `BACKLOG.md`: epics broken into user stories, each with acceptance criteria, a rough size (S/M/L), a suggested priority, and any open questions the PRD left unanswered. It asks you to resolve those questions rather than guessing.
3. For the story you pick to work on next, `solutions-architect` checks whether it forces a structural change (new service, breaking API, schema migration, cross-module ripple) and writes its finding to `ARCHITECTURE_IMPACT.md`. If the impact is significant, the session asks for your explicit approval and waits before any code gets written; if it's negligible, it says so and the orchestration proceeds directly.
4. Before any code, `product-qa-reviewer` runs a **readiness check** on the batch about to be built: every requirement maps to a story and vice versa, no story contradicts the architecture, no open question is still blocking, and every acceptance criterion is testable. `PASS` proceeds; `CONCERNS` shows you the risks and asks whether to proceed; `FAIL` goes back to the owning agent once, and to you (a question in the session) if it still fails.
5. From there, it's the same flow as any other request: `PLAN.md`, delegation to the relevant specialists, `product-qa-reviewer`, and the diff for your approval. On analyzed work, each task in `PLAN.md` is a full **task card** (see the Task cards section below).

`BACKLOG.md` persists across sessions — each time you come back to work on the next story, `product-analyst` updates it rather than starting over. A short, clearly-scoped request (like the password reset example above) skips straight past `product-analyst`/`solutions-architect` — they only add value when there's real ambiguity or structural risk to catch. The readiness check is skipped there too, for the same reason.

### Starting from a vague idea: `/discovery`

When all you have is an idea — "something to help clinics with no-shows" — `/orchestrate` can't decompose it without inventing the problem, the users, or the first version's scope. It stops and recommends `/discovery` instead. The same goes for an open-ended improvement to something that already exists ("the checkout feels clunky") — as long as the request doesn't name what to change or the outcome to reach; a style brief like "make it feel more executive" still goes straight to `ui-ux-design-system`. When improving an existing area, the skill looks at how it works today before asking what should change. That's a **skill**, not a sub-agent, on purpose: discovery is a conversation, and a sub-agent runs to completion and returns once — it can't actually wait for your answer and follow up on it (the same limitation behind the git guardrails). The skill runs in your main session, one to three questions at a time: problem and people, a divergent round (reframings, alternative solutions, the riskiest assumption), then convergence on an MVP, what's out of scope, measurable success metrics, and constraints. It plays the brief back to you for confirmation, then writes `PRODUCT_BRIEF.md` and stops.

From there, run `/orchestrate` to turn the brief into a PRD: `product-analyst` writes `PRD.md` with stable requirement IDs (`FR-1`, `NFR-1`, …), bounded by the brief — out-of-scope stays out, gaps become open questions — and the session **always asks for your approval of the PRD** before building a backlog from it. Stories in `BACKLOG.md` then cite those IDs, which is what lets the readiness check confirm nothing was dropped or invented. If you already have your own PRD or spec, skip all of this — it plays the same role. And if you'd rather skip discovery on a vague request, just say so: `/orchestrate` routes it to analysis and the gaps become open questions in the backlog.

### Starting a new project from scratch

On an empty repository, there's no codebase for an impact assessment to measure against. When the request is to build a new product or system, `solutions-architect` designs a **reference architecture** in `ARCHITECTURE.md` after `product-analyst` writes the backlog: module boundaries, stack choices with the alternatives it rejected, a high-level data model, cross-cutting concerns, and open questions. It defaults to the simplest structure that fits (a modular monolith unless something concrete justifies more), and where a stack choice depends on current outside information it tells you to ask for `deep-research-technologist` instead of answering from memory. The session always asks for your approval of that design, then the readiness check runs as usual.

## 🖼 Implementing a Screen from an Image, Figma, or Lovable

Claude reads images natively, so a screenshot or an exported Figma frame works out of the box — no extra tooling required. Attach the image and run `/orchestrate`:

```
/orchestrate Here's the checkout screen layout (image attached).
Implement it.
```

`/orchestrate` calls `ui-ux-design-system` **first**: it reads the image and writes a spec (component breakdown, spacing/color mapped to design tokens, and the Loading/Error/Empty/Success states expected for each component) before `frontend-engineer` implements it. This keeps a design handoff from skipping straight to code without going through token discipline and accessibility review.

What to attach depends on the source:
- **Screenshot / exported PNG or SVG:** attach directly, works as-is.
- **Figma:** export the frame as PNG/SVG and attach it. For higher-fidelity handoff (exact spacing and token values instead of a flat image), consider connecting [Figma's Dev Mode MCP server](https://www.figma.com/developers) so `ui-ux-design-system` can query structured design data instead of just reading a picture of it — not set up in this template, but a natural next step if you use Figma regularly.
- **Lovable:** if you're sharing a preview/screenshot, treat it like any other image. If you're sharing exported code (Lovable generates React + Tailwind), there's nothing special to do — `frontend-engineer` and `ui-ux-design-system` read code directly with the `Read` tool.

### No reference, just a style direction

You don't need an attached image to ask for a visual change — a qualitative brief works too:

```
/orchestrate Make screen "A" feel more executive.
```

`ui-ux-design-system` still goes first: it interprets the brief into concrete token changes (palette, type scale, spacing density) and writes a short rationale for why those changes read as "more executive," before `frontend-engineer` implements them.

## 🔍 Diagnostics: Audits, Recommendations, Diagrams, and Legacy Reviews

Some requests aren't asking for a code change at all — they're asking for an assessment. The `/orchestrate` triage recognizes this and routes to whichever specialist(s) fit, skipping `PLAN.md`, delegation, and the git diff entirely. Nothing gets written or changed in any of the examples below — if you then say "go ahead and implement recommendation #2," *that* becomes a new request, which goes back through triage like any other.

### Architecture, performance, and security recommendations

```
/orchestrate Based on the current codebase, what architectural
improvements would you recommend for performance and security?
```

`solutions-architect` reads the codebase against `CONTEXT.md` and returns a prioritized list of recommendations, each with rationale and a rough effort/risk estimate. If the ask is a general, unqualified "security" review rather than something clearly architectural, `devops-secops-engineer` contributes its own (dependency/infra) findings too, merged into the same report — the two agents' security scopes are complementary, not overlapping, so an unqualified ask goes to both rather than picking one.

### System diagram

```
/orchestrate Draw a diagram of the current system architecture
and its integrations.
```

`codebase-cartographer` returns a Mermaid diagram of modules/services, data stores, and external integrations — renders natively wherever the docs are viewed. This is a descriptive task with no judgment call involved, so it's handled by the cheaper of the two architecture-adjacent agents rather than `solutions-architect`.

### Test-quality audit (mutation testing)

```
/orchestrate How good are our tests on the payment module,
really — not just coverage, would they actually catch a bug?
```

`product-qa-reviewer` handles this one: high line coverage with weak assertions isn't the same as a test suite that catches broken behavior. It recommends or runs mutation testing (Stryker/mutmut/PIT, depending on the stack) and reports back which parts of the suite are actually effective.

### Legacy codebase review

```
/orchestrate I inherited this repo. Help me understand what it
does, and suggest improvements for modernization, optimization, tests,
and security.
```

This is the broadest diagnostic case, and it's the one most worth knowing about if you're adopting this template on an existing project: the [onboarding check](#onboarding-an-existing-codebase) has `codebase-cartographer` scan the codebase **once** and draft `CONTEXT.md` first (the "what does it do" part), then the diagnostic fans out to **three** specialists — `solutions-architect` (architecture/modernization/performance/app-security, reading that fresh `CONTEXT.md` as its starting map instead of re-exploring blind), `devops-secops-engineer` (dependency/infra security), and `product-qa-reviewer` (test coverage and quality) — and `/orchestrate` merges their findings into one organized report instead of handing you three disconnected ones. The codebase only gets scanned once, not once per agent that needs to understand it.

## 🧾 Task cards

Borrowed from BMAD's self-contained stories: every task in `PLAN.md` is a **card** holding what its specialist needs — goal, requirement IDs and acceptance criteria, the architecture constraints and `CONTEXT.md` decisions that apply, likely files, what's out of scope, and the tests expected. The orchestration always curated context for each specialist; the card makes that curation visible, so you can see exactly what each agent was given, and it lets a batched plan resume in a new session without rebuilding context. The card format is in `.claude/skills/orchestrate/reference/planning.md` §1; what a specialist must do with its card is in [`CLAUDE.md`](CLAUDE.md) §8. Four safeguards keep it honest:

- **Proportional:** full cards on analyzed work (path B, greenfield), minimal cards (goal, acceptance criterion, likely files) on path A.
- **Cited, not just copied:** every excerpt names its source, and the source wins if they disagree.
- **Likely files are a guess** made before anyone explored the code.
- **A starting point, not a ceiling:** a specialist can read beyond its card, but must say what it looked up (`Context beyond the card:`), so a missing constraint shows up as a card gap instead of being worked around silently. `product-qa-reviewer` then checks the delivery against the card's acceptance criteria.

## 🗂 Traceability

These files carry the project's working memory, and they're deliberately not treated the same way:

- **`PRODUCT_BRIEF.md`** (from the `/discovery` skill) and **`PRD.md`** (from `product-analyst`) are the product decisions, edited in place. The brief records only what you decided — anything unresolved stays an open question. The PRD's requirement IDs never get renumbered, and changes after your approval get a dated entry in its `## Changelog` section.

- **`BACKLOG.md`** (from `product-analyst`) is persistent — `/orchestrate` marks a story `Done` directly once it's delivered, never deleted, so it always reflects the full history of what was planned and delivered.
- **`ARCHITECTURE_IMPACT.md`** (from `solutions-architect`) is **append-only** — every assessment or audit adds a new dated section (`## YYYY-MM-DD — <title>`) instead of overwriting the last one. This is your architecture decision log: read it to see why a structural call was made, not just what the current state is.
- **`ARCHITECTURE.md`** (from `solutions-architect`) is the **living target design** — edited in place so it always shows the current intended architecture, while each change to it gets a dated entry in `ARCHITECTURE_IMPACT.md` explaining why. `CONTEXT.md` §2–3 describe what the code actually is; when the two diverge, `solutions-architect` flags it for you to decide which one is wrong.
- **`PLAN.md`** (from `/orchestrate`) is a set of task cards (see below), and ephemeral by design — it's a checklist for the task at hand, and gets overwritten by the next request. Its reasoning isn't lost, though: commit it alongside the code diff it produced, and `git log`/`git blame` on `PLAN.md` gives you that history too, tied to the actual commit that resulted from it.
