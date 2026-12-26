# Pipeline Baseline

Stack-agnostic principles for a project's CI/CD and delivery pipeline, the same way the NFR baseline (`docs/story-card-contract.md` §4) holds product requirements. Each principle has a stable ID `PIPE-<AREA>-NN` and a level. Cards reference IDs in the optional frontmatter field `pipeline: [PIPE-...]` (cards reference, never restate); `scripts/lint-cards.py` rejects an ID that is not in this file.

Reference implementations live in [`docs/examples/workflows/`](examples/workflows/). They are examples to copy and adapt (`install.sh` copies them into `docs/examples/workflows/` of the project, always overwritten); each file's header lists the IDs it applies and what to adapt. The template's tests check every example against the `core` rules that can be read from the YAML, so an example cannot drift away from them.

## Levels

| Level | Meaning |
|---|---|
| `core` | Security. Applies to any project whose CI uses secrets or credentials. A deviation needs a human decision recorded in `CONTEXT.md` §6 (what, why, who decided, until when). `code-reviewer` treats a violation in a workflow or IaC diff as a BLOCKER. |
| `recommended` | Good practice at low cost. Skip it only with a reason; `code-reviewer` treats a violation as at most MAJOR. |
| `optional` | Depends on context (plan, team size, hosting). Adopt when the cost is worth it, and record the choice in `CONTEXT.md` §6. |

## Who creates the pipeline

A pipeline is created or changed only when a story card asks for it, by `devops-secops-engineer`, following this file and the examples and citing the IDs it applies in its report. Never on an agent's own initiative. Workflow files are reviewed by the human before the PR is marked ready, like any other change.

## Gates

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-GATE-01` | recommended | CI runs the same typecheck, lint (zero warnings) and test commands the developer runs locally, each as its own job. | One definition of "green"; a failing job names what failed. |
| `PIPE-GATE-02` | recommended | When the project uses story cards, a job runs `scripts/lint-cards.py`. | A card that fails validation must not reach implementation or merge. |
| `PIPE-GATE-03` | core | A secret scan covers the full git history, with the scanner pinned to an exact version and its download verified against a SHA-256 checksum, and findings printed redacted. | An unpinned tool downloaded in CI runs with repository access; unredacted output copies the secret into the CI log. |
| `PIPE-GATE-04` | recommended | A dependency audit fails the run on high or critical advisories, and automated update PRs cover both packages and the CI actions themselves. | Known-vulnerable dependencies are the cheapest attack to prevent; actions are dependencies too. |
| `PIPE-GATE-05` | optional | A portability check fails when a lockfile or dependency set only resolves on the developer's platform. | Developers often work on a different OS or CPU than the CI runner and the host. |

## Workflow security

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-WFSEC-01` | core | Every workflow sets top-level `permissions` explicitly (`contents: read`, or `{}`); a job widens only the scopes it needs, with a comment saying why. | The default token can be broader than any job needs; a compromised step inherits it. |
| `PIPE-WFSEC-02` | core | Never use the `pull_request_target` trigger. | It runs with secrets and a write token in the context of the base branch; combined with a checkout of PR code it runs untrusted code with those secrets. |
| `PIPE-WFSEC-03` | core | `actions/checkout` in a job that uses secrets or a write token sets `persist-credentials: false`. | Otherwise the token stays in the checkout's git config, readable by every later step. |
| `PIPE-WFSEC-04` | core | A job that uses secrets on `pull_request` is skipped for draft PRs, for PRs from forks and for Dependabot PRs: `if: github.event.pull_request.draft == false && github.event.pull_request.head.repo.full_name == github.repository && github.event.pull_request.user.login != 'dependabot[bot]'`. | Marking the PR ready is the human's approval to run with credentials; fork PRs never get secrets, and must not be tempted into `pull_request_target`; GitHub passes no repository secrets to Dependabot-triggered runs, so a secret-using job would only fail red on every update PR that touches a workflow. The PR author is used, not `github.actor`: it is the same rule as the CI reviewer's and it does not change with whoever re-runs the job. A human push to a Dependabot branch is then skipped too, which is accepted. |
| `PIPE-WFSEC-05` | recommended | Pin third-party actions and tool versions (a full commit SHA for actions is best; at least an exact major tag, and exact versions for downloaded tools). | A moving reference lets an upstream change, or compromise, reach the pipeline unreviewed. |
| `PIPE-WFSEC-06` | core | Every job sets `timeout-minutes`. | A hung job holds a runner, and any secrets it was given, until the platform default (hours) and burns the minutes budget. |
| `PIPE-WFSEC-07` | recommended | Workflows triggered by pull requests set `concurrency` with `cancel-in-progress: true`; scheduled and deploy-like workflows do not cancel a run in flight. | Superseded runs waste minutes; cancelling a probe or a migration half-way is worse than waiting. |
| `PIPE-WFSEC-08` | core | Never interpolate `${{ ... }}` expressions into a `run` script: pass the value through `env` and read the variable. | PR titles, branch names and similar fields are attacker-controlled text; interpolated into a script they become code. |
| `PIPE-WFSEC-09` | recommended | Mask runtime-derived secrets (`::add-mask::`), never enable shell tracing (`set -x`) in a step that holds a secret, and never echo one. | The CI log is readable by everyone with repository access and is kept for weeks. |

## Infrastructure as code

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-IAC-01` | core | The plan in CI publishes only a one-line summary and the names of changed resources and attributes, never values; the full plan stays on the runner. | A plan prints attribute values, including ones that are secret in state. |
| `PIPE-IAC-02` | core | Apply and destroy are human-only: no workflow contains them, and a test fails if one does. | The agents and CI propose; the human who reviewed the plan changes real resources. |
| `PIPE-IAC-03` | recommended | Prefer short-lived credentials (the job's own token, OIDC federation) to stored long-lived secrets, and widen a token (for example to `contents: write`) only in the one job that needs it, behind the draft and fork gate. | A long-lived token outlives the job and the person who created it; an ephemeral one expires with the run. |
| `PIPE-IAC-04` | recommended | Pin the IaC tool version and the provider versions, commit the lock file, and run format check and validate in a job that has no secrets. | The plan in CI must equal the plan on the human's machine; validation needs no credentials. |
| `PIPE-IAC-05` | recommended | A plan that reports a change when nothing changed is fixed at its cause, never silenced with `ignore_changes` for something the code manages. | A plan comment that always says "changes" trains the reader to ignore it, which defeats the drift alarm. |
| `PIPE-IAC-06` | core | State files and variable files (`*.tfstate`, `*.tfvars`) are never tracked; the plugin cache is ignored; the lock file is tracked. | State holds secret values in plain text. |

## Deploy

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-DEPLOY-01` | recommended | Database migrations run in the production build step, before the build, and a failed migration fails the build so the previous release keeps serving. | The schema and the code that needs it ship together, with no manual step to forget. |
| `PIPE-DEPLOY-02` | core | Previews and other non-production environments never receive production data or production database credentials; with no database configured they fail closed. | A preview runs unreviewed PR code. |
| `PIPE-DEPLOY-03` | recommended | Record in `CONTEXT.md` §7 that a rollback re-promotes a build and runs no migration; recovering a schema is a forward-fix migration. | Teams that assume rollback also reverts the schema find out during the incident. |
| `PIPE-DEPLOY-04` | optional | When a preview must write data, give each PR its own isolated database branch and clean it up on close. | Shared preview data makes tests flaky and leaks between PRs; mind the plan's branch limit. |
| `PIPE-DEPLOY-05` | recommended | When the hosting platform deploys from the Git integration, keep deploy credentials out of CI. | Fewer stored secrets, fewer places to leak them. |

## Review

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-REVIEW-01` | recommended | The local `code-reviewer` gate (`delivery.md` §Code review) is the primary review, before the draft PR. | It sees the whole card diff and costs nothing in CI minutes. |
| `PIPE-REVIEW-02` | optional | An AI reviewer in CI is a focused second opinion on what the local review does not cover (security, personal data, analytics events, ADR conformance), not a repeat of it. | Two reviewers on the same questions double the cost and the noise. |
| `PIPE-REVIEW-03` | core | A CI reviewer is read-only: tools limited to reading and to PR comments (no Edit, Write or free Bash), `contents: read`, the draft and fork gate of `PIPE-WFSEC-04`, and the branch name, PR title and diff treated as untrusted data in its prompt. | It runs with a token and reads attacker-controlled text; prompt injection must not become a write. |
| `PIPE-REVIEW-04` | optional | A CI reviewer's summary comment follows the contract of `docs/story-card-contract.md` §9.1 (`CI review:` line, `FINDINGS:` counts, one line per finding) and never quotes a secret, token or personal data value, only `file:line` and the kind of data. | The inbox script parses it; a quoted secret in a comment is a leak. |
| `PIPE-REVIEW-05` | recommended | Findings reach `REVIEW_INBOX.md` by local capture at the start of the next session; the CI pipeline never writes to the repository. | CI stays read-only and the human decides what becomes a card. |

## Protecting `main`

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-MAIN-01` | core | Keep the local layers: `git-guard.sh` and its `deny` rules, and the pre-push hook with gitleaks. | They stop an agent or a mistaken push before anything leaves the machine. |
| `PIPE-MAIN-02` | recommended | Install the main-push alarm (`main-push-alarm.yml`) and make sure its failure notifies someone. | It detects what the local layers cannot stop: a push from another clone, the web editor, `--no-verify`. |
| `PIPE-MAIN-03` | optional | Server-side branch protection (a ruleset requiring a pull request). Where the plan restricts it (for example private repositories on a free plan), record the decision to go without it in `CONTEXT.md` §6. | It is the only layer that prevents a push, but may cost money. |
| `PIPE-MAIN-04` | optional | Manage repository settings as code (squash-only merges, delete head branches after merge). | Merge hygiene stays reviewable and drift is detected by the plan. |

## Observability

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-OBS-01` | recommended | Structured JSON logs carry `trace_id` (`CLAUDE.md` §4), and the error tracker's event carries the same `trace_id`. | A log line and an error report of one request can be joined. |
| `PIPE-OBS-02` | core | Error tracking and logs carry no personal data: scrub before sending, and send no request bodies, headers or user identifiers by default. | An external service is a second copy of your data under another policy. |
| `PIPE-OBS-03` | recommended | A scheduled probe calls the health endpoint over HTTPS with a time limit, fails the run on anything but success, and the run failure notifies a named person. | A health endpoint nobody calls is not monitoring. |
| `PIPE-OBS-04` | recommended | Record in `CONTEXT.md` §8 who is notified and how, and which settings only a human can configure (they are proven on the platform, not by tests). | An alert nobody receives looks identical to no incident. |

## Cost

| ID | Level | Principle | Why |
|---|---|---|---|
| `PIPE-COST-01` | recommended | Budget the CI minutes: cache dependencies, filter by path, cancel superseded runs, set timeouts, and run scheduled jobs no more often than needed (an hourly probe at an odd minute is enough for most). | Free plans cap minutes per month; a pipeline that exhausts them blocks every merge. |
| `PIPE-COST-02` | recommended | Declare the free-plan limits the project depends on (CI minutes, error events, database branches, retention) in `CONTEXT.md` or an ADR, with the alarm of `NFR-COST-01`. | A limit nobody wrote down is found when it is hit. |

## Origin

Where each group of principles came from, in a real project built with this template (a private repository on a free plan, with card-driven infrastructure work). The rules above carry no project names; this section is the only trace.

| Principles | Origin |
|---|---|
| `PIPE-GATE-01`, `-02`, `-04`, `-05` | One job per gate, a card-lint job, dependency audit and weekly update PRs, and a platform-dependency check added after a lockfile that only resolved on the developer's machine. |
| `PIPE-GATE-03`, `PIPE-MAIN-01`, `-02` | The secret scan was first only local; adding the full-history scan in CI with a checksum-verified binary, and the main-push alarm, closed what the local hooks could not see. |
| `PIPE-WFSEC-*`, `PIPE-REVIEW-03` | The CI reviewer needed a token, so the workflow was written to skip drafts and forks instead of using `pull_request_target`, with read-only tools and job-level permissions. A plan job with secrets failed red on every Dependabot PR that touched a workflow, which added the Dependabot condition to `PIPE-WFSEC-04`. |
| `PIPE-IAC-01`, `-02`, `-04`, `-06` | Plan in CI posts a one-line summary and names; a test fails if any workflow contains apply or destroy; state and variable files are guarded by a test. |
| `PIPE-IAC-03`, `-05` | A false drift on repository settings came from a read-only token that the API answered with fewer fields; the fix was the job's ephemeral token with write scope in the plan job only, behind the ready gate, rather than `ignore_changes`. |
| `PIPE-DEPLOY-*` | A build script applies migrations only in the production environment; previews had no database until a per-PR branch design was written. |
| `PIPE-REVIEW-01`, `-02`, `-04`, `-05` | The CI reviewer's prompt was narrowed to what the local review does not cover, and its output format changed to one line per finding so the inbox script could parse it. |
| `PIPE-OBS-*`, `PIPE-COST-*` | Error tracking behind a port, an hourly probe whose failure e-mails the owner, and a free-plan budget written in the stack ADR. |

## Adopting the baseline

The principles above apply to a project in one of two situations. Neither creates an obligation: a card or a deviation recorded in `CONTEXT.md` §6 is what the human decides.

**New project — a suggested R0 backlog.** [`examples/cards/r0/`](../examples/cards/r0/) holds about a dozen generic `INFRA` cards (stack ADR, app skeleton with local gates, CI gates, secret and dependency scanning, an optional CI reviewer, IaC with plan in CI, repository settings as code, protected staging and previews, migrations in the deploy, error tracking and an uptime probe, layer-boundary lint, branch protection and the main-push alarm). Each lists the `PIPE-` IDs it applies and ends its `## Notes` with a `Prune if:` line: the human removes what the project does not need (no database → no migrations card), then lints and commits the rest like any card. `scripts/install.sh --with-r0` copies them into an empty `cards/`; `--without-r0` never does. They name no vendor as a requirement: the stack is whatever ADR 0001 (the first card) records.

**Existing project — an on-demand assessment.** `scripts/check-pipeline.py` reports, one line per violation with `file:line`, every `core` rule that can be read from `.github/workflows/*.yml`. It exits 0 when it finds no workflow, so a project that already has CI and wants the check as a gate runs it with `--require-workflows` (a missing or wrong path is then an error, exit 1) and fails the job on any violation; without the flag a mistaken path passes vacuously. The default stays quiet for projects with no CI yet. The `/assess-pipeline` skill, which runs only when the human invokes it, adds the judgement part: for every other principle it records met, gap, unknown or not applicable, with evidence and a one-line effort estimate, and prints the table by level. A `core` gap is captured in `REVIEW_INBOX.md` as a MAJOR item and a `recommended` gap as a MINOR one (source `baseline`, through `scripts/review-inbox.py`; `optional` gaps appear only in the table). A deviation already recorded in `CONTEXT.md` §6 counts as met by decision. The inbox is triaged by the human, who decides what becomes a card; the skill never creates cards and never changes a workflow.
