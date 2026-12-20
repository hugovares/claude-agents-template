#!/usr/bin/env bash
# PreToolUse hook for the Bash tool: lets agents make checkpoint commits only on
# agent/* branches (created by the human), and blocks commits that rewrite
# history or skip git hooks on every branch. It also blocks the human-only
# commands (git push/checkout/switch/merge/rebase, gh pr create/merge, gh release
# create) in every form the parser recognizes — permissions.deny only matches the
# literal text `git push ...`, so `git -C . push` or `cd x && git push` slip past it. Exit 2 blocks the tool call; the
# message on stderr goes back to the agent. Silent (exit 0) when it allows.
#
# Threat model: a cooperative agent that can make mistakes, not an attacker.
# This is defense in depth next to permissions.deny — not a security boundary.
# The strongest protection against push is the agent having no push credentials.
#
# Recognized: commands chained with && || ; | & or newlines (and `\` line
# continuations), ( ... ) and { ... } groups; git global options before the
# subcommand (-c k=v, -C path — several, relative to cwd —, --no-pager, -p/-P,
# --bare, ...); a full path to git; `cd`/`pushd` earlier in the chain; prefixes
# (VAR=x, env, command, exec, nohup, time, sudo, nice, timeout N); bash/sh/zsh -c
# "...", eval "...", $( ... ) and backticks, parsed recursively; abbreviated
# long options (--amen, --no-ver); short-flag clusters (-an, -anm "msg") without
# mistaking option values (-m "-n") for flags.
# Blocks when the branch can't be determined: detached HEAD, not a git repo,
# --git-dir/--work-tree, GIT_DIR=/GIT_WORK_TREE=, a path with $VAR, an
# unparseable command (e.g. unbalanced quotes) that mentions git and commit.
#
# Known limitations (NOT recognized):
# - runtime indirection: scripts (./save.sh, make commit, npm scripts), shell
#   functions and aliases, variables (G=git; $G commit), xargs building the
#   command, other languages calling git (python -c "subprocess...", node -e);
# - git aliases (git ci with alias.ci=commit);
# - plumbing that creates commits without `git commit` (commit-tree + update-ref);
# - other commit-creating commands: cherry-pick, revert, am, stash;
# - known false positive: heredoc text is parsed as commands, so a heredoc that
#   contains "git commit" is blocked when the branch is not agent/*.
#
# - gh: only `gh <group> <command>` with flags before/between them; gh aliases
#   and `gh api` calls are not recognized.
#
# To guard more git subcommands later, add an entry to POLICIES below and the
# subcommand name to the fast-path pattern; the parser stays as is.
set -uo pipefail

input="$(cat)"

# Fast path: no subcommand guarded by POLICIES appears anywhere -> allow, no python.
case "$input" in
  *commit*|*push*|*checkout*|*switch*|*merge*|*rebase*|*gh*) ;;
  *) exit 0 ;;
esac

HOOK_INPUT="$input" exec python3 - <<'PYEOF'
from __future__ import annotations

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Callable

AGENT_BRANCHES = "agent/*"
SEPARATORS = {"&&", "||", ";", ";;", "|", "|&", "&", "(", ")", "{", "}"}
ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)
SHELLS = {"bash", "sh", "zsh"}
# Global git options that take the next word as their value (unless written --opt=value).
GLOBAL_OPTS_WITH_VALUE = {"-c", "-C", "--git-dir", "--work-tree", "--namespace",
                          "--super-prefix", "--config-env"}


@dataclass
class GitCall:
    """One `git <subcommand> ...` (or `gh <group> <command> ...`, as "gh pr create") found."""
    subcommand: str
    args: list[str]
    config: dict[str, str]            # from -c key=value / --config-env, keys lowercased
    repo_dir: str | None              # directory git will run in, if known
    repo_error: str | None = None     # why repo_dir can't be trusted


# ---------- policies: git subcommand -> rule ----------

def branch_of(repo_dir: str) -> tuple[str | None, str | None]:
    """(branch, None) or (None, reason)."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE")}
    def git(*args):
        return subprocess.run(["git", "-C", repo_dir, *args], capture_output=True, text=True, env=env)
    if not os.path.isdir(repo_dir) or git("rev-parse", "--git-dir").returncode != 0:
        return None, f"{repo_dir} is not inside a git repository"
    ref = git("symbolic-ref", "--short", "-q", "HEAD")
    if ref.returncode != 0:
        return None, f"HEAD is detached in {repo_dir}"
    return ref.stdout.strip(), None


def require_agent_branch(call: GitCall, action: str) -> list[str]:
    if call.repo_error:
        return [f"{action} blocked: {call.repo_error}, so the branch can't be determined. "
                f"{action} is only allowed on {AGENT_BRANCHES} branches."]
    branch, error = branch_of(call.repo_dir)
    if error:
        return [f"{action} blocked: {error}. {action} is only allowed on {AGENT_BRANCHES} branches."]
    if not (fnmatch.fnmatchcase(branch, AGENT_BRANCHES) and branch != "agent/"):
        return [f"{action} blocked: the current branch is '{branch}' ({call.repo_dir}). "
                f"Agents may only commit on {AGENT_BRANCHES} branches created by the human."]
    return []


COMMIT_LONG_WITH_VALUE = ["message", "file", "author", "date", "reuse-message", "reedit-message",
                          "fixup", "squash", "template", "cleanup", "trailer", "pathspec-from-file"]
COMMIT_SHORT_WITH_VALUE = set("mFCct")   # value is the rest of the word, or the next word
COMMIT_SHORT_OPTIONAL_VALUE = set("uS")  # value can only be attached: rest of the word


def commit_flags(args: list[str]) -> tuple[bool, bool]:
    """(amend, no_verify) as git would parse them, including abbreviations and clusters."""
    amend = no_verify = False
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            break
        if arg.startswith("--"):
            name, has_value, _ = arg[2:].partition("=")
            if len(name) >= 2 and "amend".startswith(name):
                amend = True
            elif len(name) >= 4 and "no-verify".startswith(name):
                no_verify = True
            elif not has_value and name and any(o.startswith(name) for o in COMMIT_LONG_WITH_VALUE):
                i += 1  # skip the option's value
        elif arg.startswith("-") and len(arg) > 1:
            for pos, ch in enumerate(arg[1:], start=1):
                if ch == "n":
                    no_verify = True
                if ch in COMMIT_SHORT_WITH_VALUE:
                    if pos == len(arg) - 1:
                        i += 1  # value is the next word
                    break
                if ch in COMMIT_SHORT_OPTIONAL_VALUE:
                    break
    return amend, no_verify


def commit_policy(call: GitCall) -> list[str]:
    problems = []
    amend, no_verify = commit_flags(call.args)
    if amend:
        problems.append("git commit --amend is blocked on every branch: "
                        "make a new checkpoint commit instead of rewriting one.")
    if no_verify:
        problems.append("git commit --no-verify/-n is blocked on every branch: git hooks must run.")
    if "core.hookspath" in call.config:
        problems.append("git -c core.hooksPath=... commit is blocked on every branch: "
                        "like --no-verify, it skips git hooks.")
    return problems + require_agent_branch(call, "git commit")


def human_only(command: str) -> Callable[[GitCall], list[str]]:
    def policy(_call: GitCall) -> list[str]:
        return [f"{command} is blocked for every agent, in every form (-C, cd, bash -c, ...): "
                f"it is human-only. Hand the user the exact command to run in their own terminal."]
    return policy


HUMAN_ONLY = ["push", "checkout", "switch", "merge", "rebase"]
HUMAN_ONLY_GH = ["gh pr create", "gh pr merge", "gh release create"]

POLICIES: dict[str, Callable[[GitCall], list[str]]] = {
    "commit": commit_policy,
    **{sub: human_only(f"git {sub}") for sub in HUMAN_ONLY},
    **{cmd: human_only(cmd) for cmd in HUMAN_ONLY_GH},
}


# ---------- command-line analysis ----------

def substitutions(command: str) -> list[str]:
    """Inner text of $( ... ) (balanced) and `...`, outside single quotes (the shell runs those)."""
    inner, i, in_single, in_double = [], 0, False, False
    while i < len(command):
        ch = command[i]
        if in_single:
            in_single = ch != "'"
            i += 1
        elif ch == "\\":
            i += 2
        elif ch == "'" and not in_double:
            in_single = True
            i += 1
        elif ch == '"':
            in_double = not in_double
            i += 1
        elif command.startswith("$(", i):
            depth, j = 1, i + 2
            while j < len(command) and depth:
                depth += {"(": 1, ")": -1}.get(command[j], 0)
                j += 1
            inner.append(command[i + 2:j - 1])
            i = j
        elif command[i] == "`":
            j = command.find("`", i + 1)
            if j == -1:
                break
            inner.append(command[i + 1:j])
            i = j + 1
        else:
            i += 1
    return inner


def tokenize(command: str) -> list[str]:
    command = command.replace("\\\n", " ").replace("\n", " ; ")
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    return list(lexer)


def segments(tokens: list[str]) -> list[list[str]]:
    """Split on control operators; '(' and ')' are kept as their own segments."""
    out, current = [], []
    for tok in tokens:
        if tok in SEPARATORS:
            if current:
                out.append(current)
            current = []
            if tok in ("(", ")"):
                out.append([tok])
        else:
            current.append(tok)
    if current:
        out.append(current)
    return out


def strip_prefixes(words: list[str]) -> tuple[list[str], dict[str, str]]:
    """Drop VAR=x assignments and env/command/exec/nohup/time/sudo/nice/timeout."""
    env: dict[str, str] = {}
    i = 0
    while i < len(words):
        w = words[i]
        m = ASSIGN_RE.match(w)
        if m:
            env[m.group(1)] = m.group(2)
            i += 1
        elif w in ("env", "command", "exec", "nohup", "time", "sudo", "nice", "timeout"):
            i += 1
            while i < len(words) and words[i].startswith("-"):
                takes_value = (w == "nice" and words[i] == "-n") or (w in ("sudo", "env") and words[i] == "-u")
                i += 2 if takes_value else 1
            if w == "timeout" and i < len(words):
                i += 1  # duration
        else:
            break
    return words[i:], env


def is_git(word: str) -> bool:
    return word == "git" or word.endswith("/git")


def is_gh(word: str) -> bool:
    return word == "gh" or word.endswith("/gh")


GH_OPTS_WITH_VALUE = {"-R", "--repo", "--hostname"}


def parse_gh(words: list[str], cwd: str | None) -> GitCall | None:
    """`gh [flags] <group> [flags] <command> ...` -> GitCall("gh <group> <command>")."""
    positional, i = [], 1
    while i < len(words) and len(positional) < 2:
        w = words[i]
        if w in GH_OPTS_WITH_VALUE:
            i += 2
            continue
        if not w.startswith("-"):
            positional.append(w)
        i += 1
    if len(positional) < 2:
        return None
    return GitCall("gh " + " ".join(positional), words[i:], {}, cwd)


def parse_git(words: list[str], env: dict[str, str], cwd: str | None) -> GitCall | None:
    config: dict[str, str] = {}
    repo_dir, repo_error = cwd, None if cwd else "the working directory is unknown"
    if "GIT_DIR" in env or "GIT_WORK_TREE" in env:
        repo_error = "GIT_DIR/GIT_WORK_TREE is set"
    i = 1
    while i < len(words) and words[i].startswith("-"):
        opt, has_value, attached = words[i].partition("=")
        if opt in GLOBAL_OPTS_WITH_VALUE and not has_value:
            value = words[i + 1] if i + 1 < len(words) else ""
            i += 2
        else:
            value = attached
            i += 1
        if opt == "-c":
            key, _, val = value.partition("=")
            config[key.lower()] = val
        elif opt == "--config-env":
            config[value.partition("=")[0].lower()] = ""
        elif opt == "-C":
            if "$" in value or "`" in value:
                repo_error = f"git -C {value} can't be resolved"
            elif repo_dir is not None:
                repo_dir = os.path.normpath(os.path.join(repo_dir, os.path.expanduser(value)))
        elif opt in ("--git-dir", "--work-tree"):
            repo_error = f"{opt} is set"
    if i >= len(words):
        return None
    return GitCall(words[i], words[i + 1:], config, repo_dir, repo_error)


def find_git_calls(command: str, cwd: str | None, depth: int = 0) -> list[GitCall]:
    """All guarded git calls in a command line, following cd and nested shells."""
    if depth > 5:
        return []
    calls: list[GitCall] = []
    for inner in substitutions(command):
        calls += find_git_calls(inner, cwd, depth + 1)
    dir_stack: list[str | None] = []
    for seg in segments(tokenize(command)):
        if seg == ["("]:
            dir_stack.append(cwd)
            continue
        if seg == [")"]:
            cwd = dir_stack.pop() if dir_stack else cwd
            continue
        words, env = strip_prefixes(seg)
        if not words:
            continue
        head = words[0]
        if head in ("cd", "pushd"):
            target = words[1] if len(words) > 1 else "~"
            if "$" in target or target == "-" or cwd is None:
                cwd = None
            else:
                cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))
        elif head in SHELLS:
            for k, w in enumerate(words[1:-1], start=1):
                if w.startswith("-") and "c" in w[1:]:
                    calls += find_git_calls(words[k + 1], cwd, depth + 1)
                    break
        elif head == "eval":
            calls += find_git_calls(" ".join(words[1:]), cwd, depth + 1)
        elif is_git(head):
            call = parse_git(words, env, cwd)
            if call and call.subcommand in POLICIES:
                calls.append(call)
        elif is_gh(head):
            call = parse_gh(words, cwd)
            if call and call.subcommand in POLICIES:
                calls.append(call)
    return calls


def main() -> int:
    try:
        payload = json.loads(os.environ.get("HOOK_INPUT", ""))
    except json.JSONDecodeError:
        return 0  # not a hook payload we understand; never break unrelated tools
    if payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    cwd = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        calls = find_git_calls(command, cwd)
    except ValueError as exc:  # shlex: unbalanced quotes and the like
        if re.search(r"\bg(it|h)\b", command) and any(re.search(rf"\b{s}\b", command) for s in POLICIES):
            print(f"commit-guard: blocked — could not parse the command ({exc}) and it mentions a "
                  f"guarded git subcommand. Rewrite it so it parses.", file=sys.stderr)
            return 2
        return 0
    problems: list[str] = []
    for call in calls:
        for p in POLICIES[call.subcommand](call):
            if p not in problems:
                problems.append(p)
    if problems:
        print("commit-guard: " + "\ncommit-guard: ".join(problems), file=sys.stderr)
        return 2
    return 0


sys.exit(main())
PYEOF
