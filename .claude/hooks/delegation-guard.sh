#!/usr/bin/env bash
# PreToolUse hook for Edit, Write, MultiEdit and NotebookEdit: on an agent/* branch, the main
# session coordinates and does not implement (/orchestrate skill). It may write only:
#   PLAN.md, SESSION_LOG.md, REVIEW_INBOX.md, CONTEXT.md, BACKLOG.md at the repository root, and
#   the frontmatter of an existing story card, cards/<name>.md (its body must stay identical).
# Anything else in the repository is blocked (exit 2, message on stderr): delegate the task card
# to a specialist with the Agent tool instead.
#
# Nothing changes:
# - inside a subagent: the input carries `agent_id` (Claude Code docs, hooks, "Hook locations":
#   tool events fired by a subagent carry the agent_id and agent_type common input fields).
#   `agent_type` alone is not used: it is also present in a main session started with --agent;
# - outside agent/*: another branch, a detached HEAD, or a path outside any git repository
#   (scratchpad, memory files) — the main session edits freely there.
#
# Fail-closed: on agent/*, in the main session, input this hook can't interpret (invalid JSON,
# missing path) or an edit it can't simulate on a card (old_string not found, ambiguous) is
# blocked with a clear message. When the JSON itself can't be parsed, the branch is read from
# $CLAUDE_PROJECT_DIR (or the working directory) and agent_id is unknown, so it blocks there too.
#
# Threat model: a cooperative main session that skips delegation by mistake, not an attacker.
# Known limitation: Bash is NOT covered. The main session can still write files through the
# shell (echo >, tee, cp, sed -i, python -c ...). The /orchestrate skill forbids it in words;
# covering every shell write is out of scope for this hook.
set -uo pipefail

input="$(cat)"
HOOK_INPUT="$input" exec python3 - <<'PYEOF'
from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import sys

AGENT_BRANCHES = "agent/*"
ROOT_FILES = {"PLAN.md", "SESSION_LOG.md", "REVIEW_INBOX.md", "CONTEXT.md", "BACKLOG.md"}
ALLOWED = "PLAN.md, SESSION_LOG.md, REVIEW_INBOX.md, CONTEXT.md, BACKLOG.md and the frontmatter of cards/*.md"


class GuardError(Exception):
    """Input or edit this hook can't interpret — blocks on agent/* (fail-closed)."""


def git(directory: str, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
    return subprocess.run(["git", "-C", directory, *args], capture_output=True, text=True, env=env)


def existing_dir(path: str) -> str:
    """Nearest existing directory at or above `path` (a new file may sit in a new directory)."""
    current = path if os.path.isdir(path) else os.path.dirname(path)
    while current and not os.path.isdir(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current or "/"


def repo_and_branch(directory: str) -> tuple[str | None, str | None]:
    """(repo top level, branch) — None for either when unknown (no repo, detached HEAD)."""
    top = git(directory, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return None, None
    ref = git(directory, "symbolic-ref", "--short", "-q", "HEAD")
    branch = ref.stdout.strip() if ref.returncode == 0 else None
    return os.path.realpath(top.stdout.strip()), branch


def on_agent_branch(branch: str | None) -> bool:
    return bool(branch) and fnmatch.fnmatchcase(branch, AGENT_BRANCHES) and branch != "agent/"


def block(message: str) -> None:
    print(f"delegation-guard: {message}", file=sys.stderr)
    sys.exit(2)


def split_frontmatter(text: str) -> tuple[str, str]:
    """(frontmatter incl. both --- lines, body). GuardError when there is none."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise GuardError("the card has no frontmatter (it must start with a --- line)")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return "".join(lines[: i + 1]), "".join(lines[i + 1:])
    raise GuardError("the card's frontmatter has no closing --- line")


def replace(text: str, old: str, new: str, replace_all: bool) -> str:
    if not old:
        raise GuardError("an edit has an empty old_string")
    count = text.count(old)
    if count == 0:
        raise GuardError("an edit's old_string is not in the file")
    if count > 1 and not replace_all:
        raise GuardError("an edit's old_string occurs more than once and replace_all is not set")
    return text.replace(old, new) if replace_all else text.replace(old, new, 1)


def simulated_result(tool: str, tool_input: dict, current: str) -> str:
    if tool == "Write":
        content = tool_input.get("content")
        if not isinstance(content, str):
            raise GuardError("Write has no string content")
        return content
    if tool == "Edit":
        edits = [tool_input]
    elif tool == "MultiEdit":
        edits = tool_input.get("edits")
        if not isinstance(edits, list) or not edits:
            raise GuardError("MultiEdit has no edits list")
    else:
        raise GuardError(f"{tool} can't be checked against a card's frontmatter")
    text = current
    for edit in edits:
        if not isinstance(edit, dict) or not isinstance(edit.get("old_string"), str) \
                or not isinstance(edit.get("new_string"), str):
            raise GuardError("an edit lacks a string old_string/new_string")
        text = replace(text, edit["old_string"], edit["new_string"], bool(edit.get("replace_all")))
    return text


def check_card(tool: str, tool_input: dict, path: str, rel: str) -> None:
    if not os.path.isfile(path):
        block(f"{rel} doesn't exist. Story cards are written by the human; the main session "
              f"may only update an existing card's frontmatter (e.g. status:).")
    with open(path, encoding="utf-8") as handle:
        current = handle.read()
    _, body_before = split_frontmatter(current)
    try:
        _, body_after = split_frontmatter(simulated_result(tool, tool_input, current))
    except GuardError as error:
        raise GuardError(f"{rel}: {error}") from None
    if body_after != body_before:
        block(f"{rel}: only the card's frontmatter may change in the main session (e.g. status:); "
              f"this edit changes its body. Cards are the human's input contract.")


def guard(payload: dict) -> None:
    if payload.get("agent_id"):
        return  # inside a subagent: specialists implement
    tool = payload.get("tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        raise GuardError("tool_input is missing or not an object")
    raw = tool_input.get("notebook_path" if tool == "NotebookEdit" else "file_path")
    if not isinstance(raw, str) or not raw:
        raise GuardError(f"{tool} has no file path")
    cwd = payload.get("cwd") or os.getcwd()
    path = os.path.realpath(os.path.join(cwd, os.path.expanduser(raw)))
    top, branch = repo_and_branch(existing_dir(path))
    if top is None or not on_agent_branch(branch):
        return  # outside a repository, or not an agent/* branch: nothing changes
    rel = os.path.relpath(path, top)
    if rel.startswith(".."):
        return  # outside the repository
    if rel in ROOT_FILES and tool != "NotebookEdit":
        return
    parts = rel.split(os.sep)
    if len(parts) == 2 and parts[0] == "cards" and parts[1].endswith(".md"):
        try:
            check_card(tool, tool_input, path, rel)
        except GuardError as error:
            block(f"couldn't check this edit ({error}), so on {branch} it is blocked "
                  f"(fail-closed). Only a card's frontmatter may change in the main session.")
        return
    block(f"on {branch}, the main session coordinates and doesn't implement: {rel} is outside "
          f"what it may write ({ALLOWED}). Delegate this task card in PLAN.md to its specialist "
          f"with the Agent tool; the specialist edits the code, product-qa-reviewer reviews it.")


def fallback_branch(payload: dict | None) -> str | None:
    directory = (payload or {}).get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return repo_and_branch(existing_dir(os.path.realpath(directory)))[1]


def main() -> None:
    payload = None
    try:
        payload = json.loads(os.environ["HOOK_INPUT"])
        if not isinstance(payload, dict):
            raise GuardError("the hook input is not a JSON object")
    except Exception as error:  # noqa: BLE001 — fail-closed below
        branch = fallback_branch(None)
        if on_agent_branch(branch):
            block(f"couldn't interpret the hook input ({error}), so on {branch} this write is "
                  f"blocked (fail-closed). Delegate the change to a specialist with the Agent tool.")
        return
    if payload.get("agent_id"):
        return
    try:
        guard(payload)
    except SystemExit:
        raise
    except Exception as error:  # noqa: BLE001 — fail-closed on agent/* only
        branch = fallback_branch(payload)
        if on_agent_branch(branch):
            block(f"couldn't check this write ({error}), so on {branch} it is blocked "
                  f"(fail-closed). Delegate the change to a specialist with the Agent tool.")


main()
PYEOF
