#!/usr/bin/env bash
# One-time copy of this template into another project — no submodule required.
# Usage: ./scripts/install.sh [--with-r0 | --without-r0] [/path/to/my-new-project]
#   --with-r0     copy the suggested R0 backlog (examples/cards/r0/*.md) into cards/, only when cards/
#                 holds no card yet (otherwise it says it skipped, and why)
#   --without-r0  never copy it and never ask
#   neither       cards/ already holds a card: say nothing (an existing project being synced);
#                 cards/ is empty and stdin is a terminal: ask, default no;
#                 stdin is not a terminal (an agent, a pipe, CI): copy nothing, print a hint, never wait
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USAGE="Usage: $0 [--with-r0 | --without-r0] [/path/to/project]"
WITH_R0=0
WITHOUT_R0=0
TARGET_DIR=""
for arg in "$@"; do
  case "$arg" in
    --with-r0) WITH_R0=1 ;;
    --without-r0) WITHOUT_R0=1 ;;
    -*) echo "Unknown option '$arg'." >&2; echo "$USAGE" >&2; exit 2 ;;
    *)
      if [ -n "$TARGET_DIR" ]; then echo "Only one target directory is allowed." >&2; echo "$USAGE" >&2; exit 2; fi
      TARGET_DIR="$arg" ;;
  esac
done
if [ "$WITH_R0" = 1 ] && [ "$WITHOUT_R0" = 1 ]; then
  echo "--with-r0 and --without-r0 cannot be used together." >&2
  echo "$USAGE" >&2
  exit 2
fi
TARGET_DIR="${TARGET_DIR:-.}"

if [ ! -d "$TARGET_DIR" ]; then
  echo "Target directory '$TARGET_DIR' does not exist." >&2
  exit 1
fi

echo "Installing claude-agents-template into $TARGET_DIR"

mkdir -p "$TARGET_DIR/.claude"
cp -R "$SCRIPT_DIR/.claude/agents" "$TARGET_DIR/.claude/"
cp -R "$SCRIPT_DIR/.claude/hooks" "$TARGET_DIR/.claude/"
cp -R "$SCRIPT_DIR/.claude/skills" "$TARGET_DIR/.claude/"
rm -f "$TARGET_DIR/.claude/hooks/commit-guard.sh"  # renamed to git-guard.sh
chmod +x "$TARGET_DIR/.claude/hooks/git-guard.sh" "$TARGET_DIR/.claude/hooks/delegation-guard.sh" "$TARGET_DIR/.claude/hooks/card-branch-guard.sh"
echo "  - copied .claude/agents/, .claude/hooks/, and .claude/skills/ (always overwritten — these are template-owned, no per-project state lives in them)"
if [ -f "$TARGET_DIR/.claude/agents/orchestrator-architect.md" ]; then
  rm -f "$TARGET_DIR/.claude/agents/orchestrator-architect.md"  # replaced by the /orchestrate skill
  echo "  - removed .claude/agents/orchestrator-architect.md: orchestration now runs in the main session via the /orchestrate skill"
fi
echo "  - .claude/hooks/test-gate.sh ships unregistered and should stay that way (see README, Mechanical quality gate)"
echo "  - this template installs no CI/CD pipeline: one is created only when a card asks for it (docs/pipeline-baseline.md); example workflows are in docs/examples/workflows/, copy what a card needs"

if [ -f "$TARGET_DIR/.claude/settings.json" ]; then
  python3 - "$SCRIPT_DIR/.claude/settings.json" "$TARGET_DIR/.claude/settings.json" <<'PYEOF'
import json, sys
template_path, target_path = sys.argv[1], sys.argv[2]
template = json.load(open(template_path))
target = json.load(open(target_path))
target.setdefault("$schema", template.get("$schema"))
perms = target.setdefault("permissions", {})
for key in ("ask", "deny", "allow"):
    template_list = template.get("permissions", {}).get(key, [])
    if not template_list:
        continue
    target_list = perms.setdefault(key, [])
    for entry in template_list:
        if entry not in target_list:
            target_list.append(entry)
# Denies earlier template versions added and the template dropped: git-guard.sh now allows a
# narrow form of each, which a literal deny would block too. Removed even if the project added
# the same entry itself (they can't be told apart).
RETIRED_DENIES = ["Bash(git push *)", "Bash(gh pr create *)"]
if "deny" in perms:
    perms["deny"] = [e for e in perms["deny"] if e not in RETIRED_DENIES]
# The guard hook was renamed commit-guard.sh -> git-guard.sh: drop the old registration.
def without_old_guard(group):
    hooks = group.get("hooks", [])
    kept = [h for h in hooks if "commit-guard.sh" not in str(h.get("command", ""))]
    return group if len(kept) == len(hooks) else ({**group, "hooks": kept} if kept else None)
for groups in target.get("hooks", {}).values():
    groups[:] = [g for g in map(without_old_guard, groups) if g is not None]
# Hooks: add each template hook command once per event; never touch the project's own hooks.
for event, template_groups in template.get("hooks", {}).items():
    target_groups = target.setdefault("hooks", {}).setdefault(event, [])
    existing = {h.get("command") for g in target_groups for h in g.get("hooks", [])}
    for group in template_groups:
        new_hooks = [h for h in group.get("hooks", []) if h.get("command") not in existing]
        if new_hooks:
            target_groups.append({**group, "hooks": new_hooks})
            existing.update(h.get("command") for h in new_hooks)
json.dump(target, open(target_path, "w"), indent=2)
open(target_path, "a").write("\n")
PYEOF
  echo "  - merged .claude/settings.json: added any new base rules and hooks from the template (each hook once), removed retired template denies (git-guard.sh guards those commands now), kept everything else you'd already added"
else
  cp "$SCRIPT_DIR/.claude/settings.json" "$TARGET_DIR/.claude/settings.json"
  echo "  - copied .claude/settings.json"
fi

cp "$SCRIPT_DIR/CLAUDE.md" "$TARGET_DIR/CLAUDE.md"
echo "  - copied CLAUDE.md"

mkdir -p "$TARGET_DIR/docs" "$TARGET_DIR/schemas"
cp "$SCRIPT_DIR/docs/story-card-contract.md" "$TARGET_DIR/docs/story-card-contract.md"
cp "$SCRIPT_DIR/docs/pipeline-baseline.md" "$TARGET_DIR/docs/pipeline-baseline.md"
cp "$SCRIPT_DIR/schemas/story-card.schema.json" "$TARGET_DIR/schemas/story-card.schema.json"
mkdir -p "$TARGET_DIR/docs/specs"
cp "$SCRIPT_DIR/docs/specs/TEMPLATE.md" "$TARGET_DIR/docs/specs/TEMPLATE.md"
echo "  - copied docs/specs/TEMPLATE.md (template-owned, always overwritten); docs/specs/<capability>.md are project-owned living specs, never touched (the template's example specs are not copied)"
mkdir -p "$TARGET_DIR/docs/examples/workflows"
cp "$SCRIPT_DIR/docs/examples/workflows/"* "$TARGET_DIR/docs/examples/workflows/"
echo "  - copied docs/story-card-contract.md, docs/pipeline-baseline.md and schemas/story-card.schema.json (always overwritten — template-owned)"
echo "  - copied docs/examples/workflows/ (reference workflows a pipeline card copies and adapts; always overwritten — template-owned; the rest of docs/examples/ is not copied)"

mkdir -p "$TARGET_DIR/scripts"
cp "$SCRIPT_DIR/scripts/lint-cards.py" "$TARGET_DIR/scripts/lint-cards.py"
cp "$SCRIPT_DIR/scripts/cardlib.py" "$TARGET_DIR/scripts/cardlib.py"
cp "$SCRIPT_DIR/scripts/cards-status.py" "$TARGET_DIR/scripts/cards-status.py"
cp "$SCRIPT_DIR/scripts/card_readiness.py" "$TARGET_DIR/scripts/card_readiness.py"
cp "$SCRIPT_DIR/scripts/session-metrics.py" "$TARGET_DIR/scripts/session-metrics.py"
cp "$SCRIPT_DIR/scripts/qa-checkout.sh" "$TARGET_DIR/scripts/qa-checkout.sh"
cp "$SCRIPT_DIR/scripts/session-tokens.py" "$TARGET_DIR/scripts/session-tokens.py"
cp "$SCRIPT_DIR/scripts/review-inbox.py" "$TARGET_DIR/scripts/review-inbox.py"
cp "$SCRIPT_DIR/scripts/check-pipeline.py" "$TARGET_DIR/scripts/check-pipeline.py"
cp "$SCRIPT_DIR/scripts/check-session-log.py" "$TARGET_DIR/scripts/check-session-log.py"
cp "$SCRIPT_DIR/scripts/tdd-check.py" "$TARGET_DIR/scripts/tdd-check.py"
chmod +x "$TARGET_DIR/scripts/check-session-log.py" "$TARGET_DIR/scripts/tdd-check.py"
echo "  - copied scripts/tdd-check.py (mechanical proof of test-first for a card: the red checkpoint, the order, the lock; run by product-qa-reviewer and the /orchestrate session; always overwritten — template-owned)"
echo "  - copied scripts/check-session-log.py (validates SESSION_LOG.md: --session at the end of a /orchestrate run, the default format check in CI; always overwritten — template-owned)"
chmod +x "$TARGET_DIR/scripts/lint-cards.py" "$TARGET_DIR/scripts/cards-status.py" "$TARGET_DIR/scripts/session-metrics.py" "$TARGET_DIR/scripts/qa-checkout.sh" "$TARGET_DIR/scripts/session-tokens.py" "$TARGET_DIR/scripts/review-inbox.py" "$TARGET_DIR/scripts/check-pipeline.py"
echo "  - copied scripts/check-pipeline.py (core rules of docs/pipeline-baseline.md read from .github/workflows, used by the /assess-pipeline skill; reports, never blocks; always overwritten — template-owned)"
echo "  - copied scripts/review-inbox.py (the only writer of REVIEW_INBOX.md items: capture of review findings, triage, status; always overwritten — template-owned)"
echo "  - copied scripts/session-tokens.py (measured token usage of a session and its subagents for SESSION_LOG.md; always overwritten — template-owned)"
echo "  - copied scripts/qa-checkout.sh (clean checkout outside the repo for product-qa-reviewer's gates; always overwritten — template-owned)"
echo "  - copied scripts/card_readiness.py (card readiness check imported by .claude/hooks/card-branch-guard.sh; always overwritten — template-owned)"
echo "  - copied scripts/lint-cards.py, scripts/cards-status.py, scripts/session-metrics.py and scripts/cardlib.py (always overwritten — template-owned)"

mkdir -p "$TARGET_DIR/scripts/git-hooks"
cp "$SCRIPT_DIR/scripts/git-hooks/pre-push" "$TARGET_DIR/scripts/git-hooks/pre-push"
chmod +x "$TARGET_DIR/scripts/git-hooks/pre-push"
echo "  - copied scripts/git-hooks/pre-push (git pre-push hook: no push to main, gitleaks on the commits sent; always overwritten — template-owned)"

# The git pre-push hook goes into the clone's own hooks directory. A project hook is never
# overwritten; an earlier copy of this one (it carries PRE_PUSH_MARKER) is updated.
PRE_PUSH_MARKER="# claude-agents-template pre-push hook"
if [ "$(git -C "$TARGET_DIR" rev-parse --show-toplevel 2>/dev/null)" != "$(cd "$TARGET_DIR" && pwd -P)" ]; then
  echo "  - WARNING: $TARGET_DIR is not the root of a git repository: git pre-push hook not installed." >&2
  echo "    After 'git init', re-run this script (or copy scripts/git-hooks/pre-push to .git/hooks/pre-push)." >&2
elif hooks_path="$(git -C "$TARGET_DIR" config --get core.hooksPath)"; then
  echo "  - WARNING: core.hooksPath is set to '$hooks_path', so git never runs .git/hooks: pre-push hook not installed." >&2
  echo "    Call scripts/git-hooks/pre-push from your own pre-push hook in '$hooks_path' (it reads the same stdin and arguments)." >&2
else
  hooks_dir="$(cd "$TARGET_DIR" && cd "$(git rev-parse --git-common-dir)" && pwd)/hooks"
  pre_push="$hooks_dir/pre-push"
  if [ -e "$pre_push" ] && ! grep -qF "$PRE_PUSH_MARKER" "$pre_push"; then
    echo "  - WARNING: $pre_push already exists and is not this template's: left untouched, template pre-push hook NOT installed." >&2
    echo "    Call scripts/git-hooks/pre-push from it (same stdin and arguments) to get the main-branch and gitleaks checks." >&2
  else
    [ -e "$pre_push" ] && action="updated" || action="installed"
    mkdir -p "$hooks_dir"
    cp "$SCRIPT_DIR/scripts/git-hooks/pre-push" "$pre_push"
    chmod +x "$pre_push"
    echo "  - $action git pre-push hook in .git/hooks/pre-push: refuses pushes to main and runs gitleaks on the commits sent (needs gitleaks installed)"
  fi
fi

if [ -f "$TARGET_DIR/requirements-dev.txt" ] && cmp -s "$SCRIPT_DIR/requirements-dev.txt" "$TARGET_DIR/requirements-dev.txt"; then
  :  # identical to the template's (e.g. created by an earlier run): nothing to say
elif [ -f "$TARGET_DIR/requirements-dev.txt" ]; then
  echo "  - WARNING: requirements-dev.txt already exists in $TARGET_DIR, leaving it untouched." >&2
  echo "    The template's dev deps are below; the card linter itself needs jsonschema and pyyaml (add any that are missing):" >&2
  grep -vE '^\s*(#|$)' "$SCRIPT_DIR/requirements-dev.txt" | sed 's/^/      /' >&2
else
  cp "$SCRIPT_DIR/requirements-dev.txt" "$TARGET_DIR/requirements-dev.txt"
  echo "  - copied requirements-dev.txt (card linter deps: python3 -m pip install -r requirements-dev.txt)"
fi

GITIGNORE="$TARGET_DIR/.gitignore"
if [ -f "$GITIGNORE" ] && grep -qxE '__pycache__/?' "$GITIGNORE"; then
  :  # already ignored: leave .gitignore untouched
else
  # Keep the file's last line intact when it has no trailing newline.
  if [ -s "$GITIGNORE" ] && [ -n "$(tail -c 1 "$GITIGNORE")" ]; then
    echo >> "$GITIGNORE"
  fi
  echo "__pycache__/" >> "$GITIGNORE"
  echo "  - added __pycache__/ to .gitignore (the card scripts create it)"
fi

if [ -d "$TARGET_DIR/cards" ]; then
  echo "  - cards/ already exists in $TARGET_DIR, leaving it untouched"
else
  mkdir "$TARGET_DIR/cards"
  touch "$TARGET_DIR/cards/.gitkeep"
  echo "  - created empty cards/ (with .gitkeep) — one story card per file, see docs/story-card-contract.md"
fi

# Suggested R0 backlog (examples/cards/r0/): copied only into a cards/ that holds no card yet.
R0_SRC="$SCRIPT_DIR/examples/cards/r0"
cards_hold_a_card() { [ -n "$(find "$TARGET_DIR/cards" -type f -name '*.md' 2>/dev/null | head -n 1)" ]; }
copy_r0() {
  cp "$R0_SRC"/*.md "$TARGET_DIR/cards/"
  echo "  - copied the suggested R0 cards into cards/ ($(ls "$R0_SRC"/*.md | wc -l | tr -d ' ') cards): prune what the project doesn't need (each card's Notes has a 'Prune if:' line), then run scripts/lint-cards.py"
}
if [ "$WITHOUT_R0" = 1 ]; then
  :  # never copy, never ask
elif cards_hold_a_card; then
  [ "$WITH_R0" = 1 ] && echo "  - --with-r0 skipped: cards/ already holds cards, and the R0 cards would collide with their IDs; copy examples/cards/r0/*.md by hand if you want them"
elif [ "$WITH_R0" = 1 ]; then
  copy_r0
elif [ -t 0 ]; then
  printf "Add the suggested R0 cards to cards/? [y/N] "
  answer=""
  read -r answer || true
  case "$answer" in
    [yY] | [yY][eE][sS]) copy_r0 ;;
    *) echo "  - R0 cards not added (re-run with --with-r0 to add them)" ;;
  esac
else
  echo "  - R0 cards not added (no terminal to ask): run with --with-r0 to add the suggested R0 cards to cards/"
fi

cp "$SCRIPT_DIR/SESSION_LOG.md.template" "$TARGET_DIR/SESSION_LOG.md.template"
echo "  - copied SESSION_LOG.md.template (entry and Metrics format, see CLAUDE.md §10; always overwritten — template-owned, your SESSION_LOG.md is never touched)"

if [ -f "$TARGET_DIR/SESSION_LOG.md" ]; then
  echo "  - SESSION_LOG.md already exists in $TARGET_DIR, leaving it untouched"
else
  cp "$SCRIPT_DIR/SESSION_LOG.md.template" "$TARGET_DIR/SESSION_LOG.md"
  echo "  - created SESSION_LOG.md from template (append-only session log, see CLAUDE.md §10)"
fi

if [ -f "$TARGET_DIR/REVIEW_INBOX.md" ]; then
  echo "  - REVIEW_INBOX.md already exists in $TARGET_DIR, leaving it untouched (project-owned: your open and triaged items)"
else
  cp "$SCRIPT_DIR/REVIEW_INBOX.md.template" "$TARGET_DIR/REVIEW_INBOX.md"
  echo "  - created REVIEW_INBOX.md from template (review findings that triggered no rework; written by scripts/review-inbox.py, triaged by you — see docs/story-card-contract.md §9.1)"
fi

if [ -f "$TARGET_DIR/CONTEXT.md" ]; then
  echo "  - CONTEXT.md already exists in $TARGET_DIR, leaving it untouched"
else
  cp "$SCRIPT_DIR/CONTEXT.md.template" "$TARGET_DIR/CONTEXT.md"
  echo "  - created CONTEXT.md from template — fill it in with this project's stack"
fi

echo "Done. Note: this is a one-time copy, not a link — re-run this script to pull future updates."
