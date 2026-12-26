---
name: assess-pipeline
description: "On-demand assessment of an existing project's CI/CD pipeline against docs/pipeline-baseline.md: runs scripts/check-pipeline.py for the core rules readable from the workflows, assesses every other principle with evidence from the repository (met, gap, unknown, not applicable, met by decision), prints a table by level, and captures core gaps (MAJOR) and recommended gaps (MINOR) in REVIEW_INBOX.md through scripts/review-inbox.py. Runs only when the human invokes /assess-pipeline; never creates cards and never changes a workflow."
disable-model-invocation: true
---

# Assess pipeline

You compare this project's pipeline with `docs/pipeline-baseline.md` and report the gaps. The human decides what to do with them at triage; **nothing here is an obligation**, and this assessment is not a gate.

## Rules
- **Runs only when the human invokes it.** Never start it on your own, from another skill or from a card.
- **Read-only, with one exception:** `REVIEW_INBOX.md`, written only through `scripts/review-inbox.py add` (never format an item line by hand). Change no workflow, IaC file, script, `CONTEXT.md` or card. Run no git command that writes, no `terraform`/`tofu` command, no `gh` call (the platform is not evidence you can read; see `unknown` below).
- **Never create a card.** A gap becomes a card only after the human triages it (`docs/story-card-contract.md` §9.1); `product-analyst` can draft the card from an item then.
- **Evidence over assertion** (`CLAUDE.md` §6): every status cites `file:line` you read in this session. No evidence → `unknown`, never a guess. Never read or print the value of a secret (`.env`, `*.tfvars`, tokens); cite the file and the kind of data only.
- Chat in the user's language; everything written to `REVIEW_INBOX.md` is in English.

## Steps
1. **Start.** `docs/pipeline-baseline.md` must exist (otherwise stop: the template's `scripts/install.sh` copies it). Read it whole: IDs, levels, principles. Read `CONTEXT.md` §3, §5–§8 if the file exists (its absence means no recorded decisions), list `docs/adr/`, and note `git rev-parse --short HEAD` for the report.
2. **Deterministic part.** Run `.venv/bin/python scripts/check-pipeline.py --json` (or `python3` when there is no venv; PyYAML is required). Without `--require-workflows`, on purpose: a project with no CI is `not applicable`, not an error (a CI gate is the one that passes the flag). Parse the JSON: `violations` (file, line, id, message), `errors` (workflows it could not read: say so, those files are `unknown`), `workflows`, `checked` (the IDs it covers). For every ID in `checked`: a violation → `gap`; none and the workflows exist → `met`; no workflow → `not applicable` (the missing CI itself is judged under `PIPE-GATE-01`). Each violation is its own evidence line.
3. **Judgement part.** Assess every other principle of the baseline, one by one, with the evidence recipe below. Look at workflows, IaC, scripts, `CONTEXT.md`, ADRs, `.claude/settings.json`; use `git ls-files` and `git check-ignore` to see what is tracked. Give each a status and a one-line **effort**: the size of the card that would close it (`S` or `M`) and what it changes, e.g. `S: add timeout-minutes to 3 jobs`.
4. **Decisions.** A deviation recorded in `CONTEXT.md` §6 ("Pipeline baseline deviations") that names the ID makes that principle `met (by decision)`, citing the `CONTEXT.md:line`, never a gap — at any level. If it names an `until` date already past, it is a `gap` again and the evidence says the decision expired. Do not judge whether the decision was wise.
5. **Print the table**, grouped by level (`core`, then `recommended`, then `optional`), one row per ID: `ID | status | evidence (file:line) | effort`. Under it: counts per level and status, the commit assessed, and the IDs you could not assess and how the human can check them (for example "branch protection: ask the code host").
6. **Capture the gaps** (steps 2–3 gaps only; `met (by decision)`, `unknown` and `not applicable` are never captured):
   - `core` gap → severity `MAJOR`; `recommended` gap → `MINOR`; `optional` gap → not captured (table only). `BLOCKER` is never used.
   - One call per gap (per violation for the script's rules), with the text on stdin through a **quoted** heredoc:
     ```bash
     python3 scripts/review-inbox.py add --source baseline --severity <MAJOR|MINOR> --card - --ref - --where <file:line> --text - <<'EOF'
     <PIPE-ID> <problem> — <why it matters> — <fix> (effort S|M)
     EOF
     ```
     The text quotes repository evidence, and the shell still expands `$(...)`, backticks and `$VAR` inside double quotes, so a quoted workflow snippet would run a command or leak an environment value into the committed `REVIEW_INBOX.md`; `<<'EOF'` expands nothing. Never put evidence inside double quotes on the command line. `--where` is the evidence, or the file that should hold the missing piece (for example `.github/workflows/ci.yml:1`). The text before the first ` — ` is the problem the dedup compares: start it with the ID and keep it stable between runs (no counts, no dates), and put why and fix after it.
   - The script skips a gap already open or already triaged, so **running the assessment again adds nothing new**. Report its tally (`added`, `skipped`) from its own output.
7. **Close.** Say that triage decides: `python3 scripts/review-inbox.py status` tells when it is due, and each item ends `promoted`, `discarded` or `merged`. List nothing as "to do". Do not commit; `REVIEW_INBOX.md` is the human's to review.

## Evidence recipes (principles `scripts/check-pipeline.py` does not decide)
Use "no CI" below for a repository with no `.github/workflows/*.yml`. When there is no CI, record **one** gap, `PIPE-GATE-01` (recommended), and mark the principles that only make sense inside a workflow `not applicable` instead of listing them all as gaps.

| ID | Look for | `met` when | `not applicable` when |
|---|---|---|---|
| `PIPE-GATE-01` | jobs running the typecheck, lint and test commands of `CONTEXT.md` §5 | each is its own job, lint allows zero warnings | — (no CI is the gap) |
| `PIPE-GATE-02` | a job running `scripts/lint-cards.py` | present | no `cards/` directory |
| `PIPE-GATE-03` | a secret-scan job (the script already checks a gitleaks one) | a scanner runs over the full history, pinned and checksum-verified, output redacted | no CI, or no CI job uses secrets |
| `PIPE-GATE-04` | an audit step failing on high or critical; `.github/dependabot.yml` or a Renovate config | both the audit and automated updates for packages and for the actions | no third-party dependencies |
| `PIPE-GATE-05` | a frozen-lockfile install on the CI runner's platform | present | one platform for developers, CI and host |
| `PIPE-WFSEC-05` | every `uses:` and every downloaded tool | a full SHA or an exact version, none on a branch or `latest` | no CI |
| `PIPE-WFSEC-07` | `concurrency` with `cancel-in-progress: true` on pull-request workflows; none on scheduled or deploy ones | yes | no CI |
| `PIPE-WFSEC-09` | `set -x`, `echo` of a variable holding a secret, `::add-mask::` for runtime-derived secrets | none of the first two | no CI |
| `PIPE-IAC-01` | the plan step and what it posts | only the summary line and names leave the runner | no IaC plan in CI |
| `PIPE-IAC-03`, `-04` | credentials (job token, OIDC vs. stored token), pinned tool and provider versions, tracked lock file, fmt/validate in a job with no secrets | as the principle says | no IaC |
| `PIPE-IAC-05` | `ignore_changes` on something the code manages; `CONTEXT.md` or ADRs mentioning a plan that "always changes" | none | no IaC |
| `PIPE-IAC-06` (core) | `git ls-files` for `*.tfstate*`, `*.tfvars`; `.gitignore` and `git check-ignore` for the plugin cache; the lock file tracked | no state or variable file tracked, cache ignored, lock tracked | no IaC |
| `PIPE-DEPLOY-01` | the production build or release script running migrations before the build, failing the build on error | yes | no database or no migrations directory |
| `PIPE-DEPLOY-02` (core) | where the database credential is scoped (IaC variables, environment definitions, `CONTEXT.md`) | production-only, previews fail closed | no preview or non-production environment |
| `PIPE-DEPLOY-03` | `CONTEXT.md` §7 | states that a rollback runs no migration and a schema is recovered by a forward fix | no database |
| `PIPE-DEPLOY-04` | previews that write data | one isolated database per PR, cleaned up on close | previews write no data |
| `PIPE-DEPLOY-05` | deploy tokens in workflows when the host deploys from its Git integration | none in CI | no Git-integration deploys |
| `PIPE-REVIEW-01` | `.claude/agents/code-reviewer.md` and the review gate in `.claude/skills/orchestrate/reference/delivery.md` | both present | the project does not use the template's agents |
| `PIPE-REVIEW-02`, `-04` | an AI reviewer workflow; its prompt's scope and the §9.1 comment contract | focused on what the local review misses and in the contract format | no AI reviewer in CI |
| `PIPE-REVIEW-03` (core) | the script's result for a reviewer on `pull_request` | no violation | no AI reviewer in CI |
| `PIPE-REVIEW-05` | `git commit` or `git push` in any workflow; `scripts/review-inbox.py` present | CI never writes the repository | no CI |
| `PIPE-OBS-01`, `-02` (core) | structured logs with `trace_id` in the code; the error tracker's configuration (scrubbing, personal data off, `trace_id` tag) | as the principle says | no error tracker (`-02`) |
| `PIPE-OBS-03` | a scheduled workflow probing the health endpoint over HTTPS with a time limit that fails the run | yes | nothing deployed |
| `PIPE-OBS-04` | `CONTEXT.md` §8: who is notified and how, and the settings only a human can configure | filled in | nothing deployed |
| `PIPE-MAIN-01` (core) | `.claude/hooks/git-guard.sh` registered in `.claude/settings.json` with the `deny` rules; `scripts/git-hooks/pre-push` and, in a git checkout, `.git/hooks/pre-push` carrying the template's marker | both layers installed | the project does not use the template's guard |
| `PIPE-MAIN-02` | a workflow on `push` to `main` that checks the pushed commit belongs to a merged pull request, and who is notified | present | no CI |
| `PIPE-MAIN-03` | IaC for a branch protection or ruleset, or a recorded decision | present | — (`unknown` when only the host can show it) |
| `PIPE-MAIN-04` | IaC for the repository's merge settings | present | no IaC |
| `PIPE-COST-01` | dependency cache, `paths` filters, cancelled superseded runs, timeouts, the schedule's frequency | most present | no CI |
| `PIPE-COST-02` | the free-plan limits declared in `CONTEXT.md` or an ADR, with the `NFR-COST-01` alarm | declared | no plan with limits |

**`unknown`** is the honest status for anything only the platform can show (branch protection as set on the host, repository secrets, a deployment's environment variables) when neither IaC nor `CONTEXT.md` states it: say what to check and where, and capture nothing.
