#!/usr/bin/env bash
# UserPromptSubmit hook: card work starts on its own branch.
#
# A prompt that starts with `/orchestrate <CARD-ID>` is blocked unless the current branch is
# `agent/<CARD-ID>`: commits are only allowed on `agent/*` (CLAUDE.md §1), and one card per
# session on its own branch keeps checkpoints and the SESSION_LOG entry together. The
# message (stderr, exit 2 — Claude Code shows it to the human and the prompt is not sent)
# gives the plain git commands to fix it, no aliases.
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

HOOK_INPUT="$input" exec python3 - <<'PYEOF'
import json
import os
import re
import subprocess
import sys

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
