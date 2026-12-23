#!/usr/bin/env bash
# UserPromptSubmit hook: card work starts on its own branch.
#
# A prompt that starts with `/orchestrate <CARD-ID>` is blocked unless the current branch is
# `agent/<CARD-ID>`: commits are only allowed on `agent/*` (CLAUDE.md §1), and one card per
# session on its own branch keeps checkpoints and the SESSION_LOG entry together. The
# message (stderr, exit 2 — Claude Code shows it to the human and the prompt is not sent)
# gives the plain git commands to fix it, no aliases.
#
# After the branch check it also blocks a card that is not ready to start (a missing card, a
# done or blocked one, open questions, dependencies not done, or a last SESSION_LOG.md entry
# `blocked-*` with no later commit on the card) — rules in scripts/card_readiness.py, the same
# readiness rules as scripts/cards-status.py. That check needs yaml, which lives only in the
# project venv (CONTEXT.md §5): the hook runs on "$CLAUDE_PROJECT_DIR"/.venv/bin/python when it
# exists, else this repo's .venv, else python3. If the check cannot run (yaml missing, any
# error) the prompt is allowed and a `systemMessage` JSON on stdout shows the human why (a
# missing scripts/card_readiness.py says to re-run install.sh, a missing yaml says venv)
# (hooks docs, "JSON output": systemMessage = warning shown to the user; plain stdout would
# go into Claude's context instead).
#
# Passes through: any prompt that doesn't start with `/orchestrate`, and `/orchestrate`
# followed by free text instead of a card ID (`/orchestrate implement ...`).
# A card ID is the first word after `/orchestrate`: an uppercase prefix, `-`, digits, and
# optional suffixes (`CAT-002`, `INFRA-001-b2`).
# Fails open (allows) on input it can't parse or outside a git repository: it guards the
# human's own prompt, so a hook error must never lock them out.
set -uo pipefail

input="$(cat)"
case "$input" in
  *'/orchestrate'*) ;;
  *) exit 0 ;;  # fast path: most prompts never start Python
esac

hook_dir="$(cd "$(dirname "$0")" && pwd)"
py=python3
for venv in "${CLAUDE_PROJECT_DIR:-}" "$hook_dir/../.."; do
  if [ -n "$venv" ] && [ -x "$venv/.venv/bin/python" ]; then py="$venv/.venv/bin/python"; break; fi
done

HOOK_INPUT="$input" HOOK_SCRIPTS_DIR="$hook_dir/../../scripts" exec "$py" - <<'PYEOF'
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CARD_ID = re.compile(r"[A-Z][A-Z0-9]*-[0-9]+(?:-[A-Za-z0-9]+)*")

try:
    data = json.loads(os.environ["HOOK_INPUT"])
    prompt = data.get("prompt")
except (json.JSONDecodeError, AttributeError):
    sys.exit(0)
if not isinstance(prompt, str):
    sys.exit(0)

words = prompt.strip().split()
if len(words) < 2 or words[0] != "/orchestrate" or not CARD_ID.fullmatch(words[1]):
    sys.exit(0)
card = words[1]

cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
try:
    inside = subprocess.run(["git", "-C", cwd, "rev-parse", "--is-inside-work-tree"],
                            capture_output=True, text=True)
except OSError:
    sys.exit(0)
if inside.returncode != 0:
    sys.exit(0)
branch = subprocess.run(["git", "-C", cwd, "symbolic-ref", "--short", "-q", "HEAD"],
                        capture_output=True, text=True).stdout.strip()

expected = f"agent/{card}"
if branch == expected:
    try:
        top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True).stdout.strip()
        sys.path.insert(0, os.environ["HOOK_SCRIPTS_DIR"])
        import card_readiness
        reason = card_readiness.blocking_reason(Path(top), card)
    except Exception as exc:  # fail open, visibly: say which of the three causes it is
        if isinstance(exc, ImportError) and exc.name in ("card_readiness", "cardlib"):
            fix = ("scripts/card_readiness.py or scripts/cardlib.py is missing from this project: "
                   "re-run the template's scripts/install.sh on it.")
        elif isinstance(exc, ImportError):
            fix = (f"the Python module '{exc.name}' is missing. The check needs the project venv: "
                   "install requirements-dev.txt in .venv (CONTEXT.md section 5) so the hook can run "
                   ".venv/bin/python.")
        else:
            fix = "unexpected error, see above."
        print(json.dumps({"systemMessage": (
            f"card-branch-guard: readiness check skipped for {card} ({type(exc).__name__}: {exc}). "
            f"The prompt was allowed. {fix}")}))
        sys.exit(0)
    if reason:
        print(f"card-branch-guard: {reason}", file=sys.stderr)
        sys.exit(2)
    sys.exit(0)

current = f"'{branch}'" if branch else "a detached HEAD"
print(f"""card-branch-guard: /orchestrate {card} must run on branch '{expected}', but this is {current}.
Card work commits only on its own agent/* branch (CLAUDE.md §1). In your terminal, with your changes committed or stashed first:

  git switch main && git pull --ff-only && git switch -c {expected}

If '{expected}' already exists:

  git switch {expected}

Then start a fresh Claude Code session there and send the prompt again.""", file=sys.stderr)
sys.exit(2)
PYEOF
