#!/usr/bin/env bash
# PreToolUse hook for the Bash tool (git-guard, formerly commit-guard): guards git and gh, and
# also terraform, tofu and in-place stream edits (sed -i, perl -i). Policies (POLICIES below):
# - agent/* branches only (created by the human): git commit, cherry-pick, revert, am, and
#   reset --hard/--soft/--keep/--merge. commit --amend, -n/--no-verify and -c core.hooksPath
#   are blocked on every branch.
# - git push, main session only (never a subagent): exactly
#   `git push [-u|--set-upstream] origin <current branch>` with the current branch agent/*.
#   Anything else is human-only: another branch or remote, main, a refspec with `:` or `+`,
#   HEAD, any other option (--force, --force-with-lease, --delete, --all, --mirror, --tags,
#   --no-verify, ...) and any git -c/--config-env (e.g. -c core.hooksPath= would skip
#   git's pre-push hook). The git pre-push hook (scripts/git-hooks/pre-push) checks every push
#   again: none to main, gitleaks over the commits sent.
# - gh pr create, main session only: a draft (--draft/-d) with --base main (-B main), from the
#   current agent/* branch. Blocked: no --draft (or --draft=false), another or no base, --web,
#   --head other than the current branch, -R/--repo/--hostname.
# - human-only, on every branch: git checkout/switch/merge/rebase/pull, worktree add,
#   commit-tree, update-ref, symbolic-ref that writes (two args or -d), branch -f/-d/-D/-m/-M/
#   -c/-C; gh pr ready, gh pr merge, gh pr review --approve/-a, gh release create, gh repo sync,
#   and gh api with a write method
#   (-X POST/PUT/PATCH/DELETE, or -f/-F/--field/--raw-field/--input without -X GET).
# - human-only, terraform and tofu alike (TF_POLICIES): apply, destroy, import, refresh, taint,
#   untaint, force-unlock, test (it applies real resources); state rm/mv/push/replace-provider;
#   workspace new/delete/select; init -migrate-state/-force-copy. Reads that print secrets in
#   plain text are human-only too: state pull, output -json/-raw, show -json (plain output and
#   show mask sensitive values). Everything else (init, plan, plan -destroy, validate, fmt, show,
#   output, state list/show, workspace list/show, ...) is allowed.
# - in-place edits, on every branch (CLAUDE.md §2: the flags differ between GNU and macOS):
#   sed/gsed -i/-i.bak/-ni/-Ei/--in-place[=SUF] (and unambiguous abbreviations), perl -i/-pi/
#   -i.bak, wherever the option sits. Use the Edit tool, or read-modify-write
#   (`sed ... f > f.tmp && mv f.tmp f`). Plain sed/perl without -i is allowed. They live in this
#   hook, not a sibling, because the parser below (heredocs, cd, -C, bash -c, eval, $( ), prefixes)
#   is what finds them; a second hook would copy it and drift.
# Guarded commands are caught in every form the parser recognizes — permissions.deny only
# matches the literal text `git checkout ...`, so `git -C . checkout` or `cd x && git checkout`
# slip past it; git push and gh pr create have no deny entry at all (it would also block their
# allowed form).
# Exit 2 blocks the tool call; the message on stderr goes back to the agent. Silent (exit 0)
# when it allows.
#
# Threat model: a cooperative agent that can make mistakes, not an attacker.
# This is defense in depth next to permissions.deny — not a security
# boundary. The merge into main stays human: protect main on the platform where you can.
#
# Recognized: commands chained with && || ; | & or newlines (and `\` line
# continuations), ( ... ) and { ... } groups; git global options before the
# subcommand (-c k=v, -C path — several, relative to cwd —, --no-pager, -p/-P,
# --bare, ...); a full path to git; `cd`/`pushd` earlier in the chain; prefixes
# (VAR=x, env, command, exec, nohup, time, sudo, nice, timeout N); bash/sh/zsh -c
# "...", eval "...", $( ... ) and backticks, parsed recursively; abbreviated
# long options (--amen, --no-ver); short-flag clusters (-an, -anm "msg") without
# mistaking option values (-m "-n") for flags. Heredoc bodies (<<EOF, <<-EOF, <<'EOF',
# <<"EOF") are data and are dropped before parsing — unless the heredoc feeds bash/sh/zsh
# without -c, whose body is commands and is parsed.
# Blocks when the branch can't be determined: detached HEAD, not a git repo,
# --git-dir/--work-tree, GIT_DIR=/GIT_WORK_TREE=, a path with $VAR, an
# unparseable command (e.g. unbalanced quotes) that mentions git and a guarded name.
#
# Known limitations (NOT recognized):
# - runtime indirection: scripts (./save.sh, make commit, npm scripts), shell
#   functions and aliases, variables (G=git; $G commit), xargs building the
#   command, other languages calling git (python -c "subprocess...", node -e);
# - git and gh aliases (git ci with alias.ci=commit);
# - abbreviated long options for branch/reset (--dele, --har); commit's are recognized;
# - git reset <commit> without a mode (mixed) is allowed: it is local and the reflog
#   recovers it; git stash has no policy;
# - a heredoc piped into a shell (cat <<EOF | bash): its body is dropped as data;
# - gh: only `gh <group> <command>` and `gh api` with flags before/between them.
# - sed/perl in-place edits through xargs or find -exec (runtime indirection, like the rest), and
#   in-place edits written in other languages;
# - terraform/tofu: only the binaries themselves (bare or full path, global options such as
#   -chdir=DIR before the subcommand). Not covered: provider CLIs that change the same
#   infrastructure (vercel, neonctl, aws, ...), terragrunt, scripts/Makefiles/aliases that call
#   terraform indirectly, and expressions that unmask secrets inside terraform console.
#
# In-place editors: the fast path also lets sed/gsed/perl through to the parser.
# To guard more subcommands later, add an entry to POLICIES (TF_POLICIES for terraform/tofu)
# below and the name to the fast-path pattern; the parser stays as is.
set -uo pipefail

input="$(cat)"

# Fast path: no name guarded by POLICIES appears anywhere -> allow, no python.
# `am` and `gh` are short enough to sit inside ordinary words ("amount", "though"), so they
# must stand alone: am after whitespace; gh at the start, after a separator, a path `/` or an
# escaped JSON newline/tab (\n, \t); both followed by whitespace, a quote, a backslash or the end.
re_names='commit|push|checkout|switch|merge|rebase|pull|worktree|update-ref|symbolic-ref|branch|reset|cherry-pick|revert'
re_am='[[:space:]]am([[:space:]"\\]|$)'
re_gh='(^|[[:space:]"/;&|(`]|\\[nt])gh([[:space:]"\\]|$)'
# terraform/tofu: whole words, same boundaries as gh ("terraforming" or "tofu-x" don't match).
re_tf='(^|[[:space:]"/;&|(`]|\\[nt])(terraform|tofu)([[:space:]"\\]|$)'
# sed/gsed/perl: same boundaries ("sedan" or "perlite" don't match).
re_ed='(^|[[:space:]"'"'"'/;&|(`]|\\[nt])(g?sed|perl)([[:space:]"\\]|$)'
if ! [[ $input =~ $re_names || $input =~ $re_am || $input =~ $re_gh || $input =~ $re_tf || $input =~ $re_ed ]]; then
  exit 0
fi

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


def require_agent_branch(call: GitCall, action: str, verb: str = "commit") -> list[str]:
    if call.repo_error:
        return [f"{action} blocked: {call.repo_error}, so the branch can't be determined. "
                f"{action} is only allowed on {AGENT_BRANCHES} branches."]
    branch, error = branch_of(call.repo_dir)
    if error:
        return [f"{action} blocked: {error}. {action} is only allowed on {AGENT_BRANCHES} branches."]
    if not (fnmatch.fnmatchcase(branch, AGENT_BRANCHES) and branch != "agent/"):
        return [f"{action} blocked: the current branch is '{branch}' ({call.repo_dir}). "
                f"Agents may only {verb} on {AGENT_BRANCHES} branches created by the human."]
    return []


def has_option(args: list[str], shorts: str, longs: set[str], short_with_value: str = "") -> bool:
    """Any of the options before `--`: long names exact (--x, --x=v); short flags also in clusters (-Df)."""
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            break
        if arg.startswith("--"):
            if arg[2:].partition("=")[0] in longs:
                return True
        elif arg.startswith("-") and len(arg) > 1:
            for pos, ch in enumerate(arg[1:], start=1):
                if ch in shorts:
                    return True
                if ch in short_with_value:
                    if pos == len(arg) - 1:
                        i += 1  # value is the next word
                    break
    return False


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


IS_SUBAGENT = False  # set in main(): Claude Code adds agent_id to a hook's input only in a subagent
PUSH_REMOTE = "origin"
PUSH_UPSTREAM_FLAGS = {"-u", "--set-upstream"}
PUSH_ALLOWED = f"`git push [-u|--set-upstream] {PUSH_REMOTE} <current branch>` on an {AGENT_BRANCHES} branch"


def main_session_only(action: str) -> list[str]:
    if IS_SUBAGENT:
        return [f"{action} is blocked in a subagent: only the main session (the /orchestrate run) "
                f"pushes and opens pull requests. Report back instead."]
    return []


def push_policy(call: GitCall) -> list[str]:
    """Only `git push [-u|--set-upstream] origin <current agent/* branch>`, from the main session."""
    blocked = "git push is blocked"
    problems = main_session_only("git push")
    if call.config:
        problems.append(f"{blocked} with git -c/--config-env ({', '.join(sorted(call.config))}): "
                        f"it could skip the pre-push hook. Allowed: {PUSH_ALLOWED}.")
    if call.repo_error:
        return problems + [f"{blocked}: {call.repo_error}, so the branch can't be determined. "
                           f"Allowed: {PUSH_ALLOWED}."]
    branch, error = branch_of(call.repo_dir)
    if error:
        return problems + [f"{blocked}: {error}. Allowed: {PUSH_ALLOWED}."]
    options = [a for a in call.args if a.startswith("-")]
    positional = [a for a in call.args if not a.startswith("-")]
    extra = [a for a in options if a not in PUSH_UPSTREAM_FLAGS]
    on_agent_branch = fnmatch.fnmatchcase(branch, AGENT_BRANCHES) and branch != "agent/"
    if extra:
        problems.append(f"{blocked} with {' '.join(extra)}: that form is human-only. Allowed: {PUSH_ALLOWED}.")
    elif not on_agent_branch:
        problems.append(f"{blocked}: the current branch is '{branch}' ({call.repo_dir}). "
                        f"Allowed: {PUSH_ALLOWED}; pushing any other branch is human-only.")
    elif positional != [PUSH_REMOTE, branch]:
        problems.append(f"{blocked}: `git push {' '.join(call.args)}` names "
                        f"{'no remote and branch' if not positional else ' '.join(positional)}; "
                        f"the only allowed push from here is `git push -u {PUSH_REMOTE} {branch}` "
                        f"(no refspec with ':' or '+', no other remote or branch). Anything else is human-only.")
    return problems


PR_BASE = "main"
PR_ALLOWED = f"`gh pr create --draft --base {PR_BASE} ...` from an {AGENT_BRANCHES} branch"
# gh pr create / gh pr review options that take a value (pflag: --x v, --x=v, -x v, -xv).
GH_PR_LONG_WITH_VALUE = {"title", "body", "body-file", "base", "head", "assignee", "label", "milestone",
                         "project", "reviewer", "template", "recover", "repo"}
GH_PR_SHORT_WITH_VALUE = set("tbFBHalmprTR")


def gh_flags(args: list[str]) -> list[tuple[str, str | None]]:
    """(name, value) per option, as gh's pflag parser reads them; long names without `--`,
    short ones as one letter. Short boolean flags may cluster (-dw); a value ends a cluster."""
    found: list[tuple[str, str | None]] = []
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            break
        if arg.startswith("--"):
            name, eq, value = arg[2:].partition("=")
            if not eq and name in GH_PR_LONG_WITH_VALUE:
                value, i = (args[i] if i < len(args) else ""), i + 1
            found.append((name, value if (eq or name in GH_PR_LONG_WITH_VALUE) else None))
        elif arg.startswith("-") and len(arg) > 1:
            for pos, ch in enumerate(arg[1:], start=1):
                rest = arg[pos + 1:]
                if rest.startswith("="):  # -d=false, -Bmain's sibling -B=main
                    found.append((ch, rest[1:]))
                    break
                if ch in GH_PR_SHORT_WITH_VALUE:
                    if rest:
                        value = rest
                    else:
                        value, i = (args[i] if i < len(args) else ""), i + 1
                    found.append((ch, value))
                    break
                found.append((ch, None))
    return found


def gh_bool(flags: list[tuple[str, str | None]], names: set[str]) -> bool:
    """A boolean flag's final value: pflag lets the last occurrence win and reads --x=false."""
    result = False
    for name, value in flags:
        if name in names:
            result = value is None or value.strip().lower() not in ("false", "0", "f")
    return result


def gh_pr_create_policy(call: GitCall) -> list[str]:
    """Only a draft PR into main, from the current agent/* branch, from the main session."""
    blocked = "gh pr create is blocked"
    problems = main_session_only("gh pr create")
    flags = gh_flags(call.args)
    names = {n for n, _ in flags}
    values = {n: v for n, v in flags}
    if call.config or names & {"R", "repo"}:
        problems.append(f"{blocked} with -R/--repo/--hostname: the PR goes to this clone's own "
                        f"repository. Allowed: {PR_ALLOWED}.")
    if not gh_bool(flags, {"d", "draft"}):
        problems.append(f"{blocked} without --draft: only a draft PR is allowed; marking it ready "
                        f"and merging are human-only. Allowed: {PR_ALLOWED}.")
    if gh_bool(flags, {"w", "web"}):
        problems.append(f"{blocked} with --web: it finishes the PR in a browser, outside this check. "
                        f"Allowed: {PR_ALLOWED}.")
    base = values.get("base", values.get("B"))
    if base != PR_BASE:
        problems.append(f"{blocked}: the base must be given as --base {PR_BASE} "
                        f"({'none given' if base is None else f'got {base}'}). Allowed: {PR_ALLOWED}.")
    problems += require_agent_branch(call, "gh pr create", verb="open a pull request")
    head = values.get("head", values.get("H"))
    if head is not None and not problems:
        branch, _ = branch_of(call.repo_dir)
        if head != branch:
            problems.append(f"{blocked} with --head {head}: the PR must come from the current branch "
                            f"'{branch}'. Allowed: {PR_ALLOWED}.")
    return problems


def gh_pr_review_policy(call: GitCall) -> list[str]:
    """Comments and change requests are fine; approving is the human's review."""
    if gh_bool(gh_flags(call.args), {"a", "approve"}):
        return human_only("gh pr review --approve")(call)
    return []


def human_only(command: str) -> Callable[[GitCall], list[str]]:
    def policy(_call: GitCall) -> list[str]:
        return [f"{command} is blocked for every agent, in every form (-C, cd, bash -c, ...): "
                f"it is human-only. Hand the user the exact command to run in their own terminal."]
    return policy


def agent_branch_only(action: str) -> Callable[[GitCall], list[str]]:
    return lambda call: require_agent_branch(call, action, verb=f"run {action}")


BRANCH_WRITE = "git branch -f/-d/-D/-m/-M/-c/-C"


def branch_policy(call: GitCall) -> list[str]:
    """Listing and `git branch <name>` are fine; deleting, renaming, copying or forcing is not."""
    if has_option(call.args, "dDfmMcC", {"force", "delete", "move", "copy"}, short_with_value="u"):
        return human_only(BRANCH_WRITE)(call)
    return []


def worktree_policy(call: GitCall) -> list[str]:
    sub = next((a for a in call.args if not a.startswith("-")), None)
    return human_only("git worktree add")(call) if sub == "add" else []


def symbolic_ref_policy(call: GitCall) -> list[str]:
    """Reading (`symbolic-ref HEAD`) is fine; setting (two arguments) or deleting (-d) is not."""
    positional, i = 0, 0
    while i < len(call.args):
        arg = call.args[i]
        i += 1
        if arg == "-m":
            i += 1  # reason
        elif not arg.startswith("-"):
            positional += 1
    if positional >= 2 or has_option(call.args, "d", {"delete"}, short_with_value="m"):
        return human_only("git symbolic-ref (write)")(call)
    return []


RESET_MODES = {"hard", "soft", "keep", "merge"}
RESET_ACTION = "git reset --hard/--soft/--keep/--merge"


def reset_policy(call: GitCall) -> list[str]:
    """Plain `git reset [<commit>] [-- <path>]` (mixed) only touches the index: allowed."""
    if has_option(call.args, "", RESET_MODES):
        return agent_branch_only(RESET_ACTION)(call)
    return []


GH_API_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
GH_API_BODY_OPTS = {"-f", "-F", "--field", "--raw-field", "--input"}
GH_API_OPTS_WITH_VALUE = {"-X", "--method", "-H", "--header", "-q", "--jq", "-t", "--template",
                          "-p", "--preview", "--cache", "--hostname", *GH_API_BODY_OPTS}


def gh_api_method(args: list[str]) -> str:
    """The HTTP method gh will use: -X/--method, else POST when a field/body is given, else GET."""
    method, has_body, i = None, False, 0
    while i < len(args):
        arg = args[i]
        i += 1
        name, attached, value = arg, False, ""
        if arg.startswith("--"):
            name, eq, value = arg.partition("=")
            attached = bool(eq)
        elif arg[:2] in ("-X", "-f", "-F") and len(arg) > 2:
            name, attached, value = arg[:2], True, arg[2:]
        if name in GH_API_OPTS_WITH_VALUE and not attached:
            value = args[i] if i < len(args) else ""
            i += 1
        if name in ("-X", "--method"):
            method = value.upper()
        elif name in GH_API_BODY_OPTS:
            has_body = True
    return method or ("POST" if has_body else "GET")


def gh_api_policy(call: GitCall) -> list[str]:
    method = gh_api_method(call.args)
    return human_only(f"gh api with method {method}")(call) if method in GH_API_WRITE_METHODS else []


# ---------- terraform / tofu ----------

TF_TOOLS = ("terraform", "tofu")
# Change real resources or state, or (test) apply and destroy real resources from run blocks.
TF_HUMAN_ONLY = ["apply", "destroy", "import", "refresh", "taint", "untaint", "force-unlock", "test"]
TF_STATE_WRITES = {"rm", "mv", "push", "replace-provider"}
TF_WORKSPACE_WRITES = {"new", "delete", "select"}
TF_INIT_STATE_COPY = {"migrate-state", "force-copy"}


def tf_human_only(command: str) -> list[str]:
    return [f"{command} is blocked for every agent, in every form (-chdir, cd, bash -c, ...): it "
            f"changes real infrastructure or state, so it is human-only. Run plan, then hand the "
            f"user the exact command to run in their own terminal after they review the plan."]


def tf_secret_read(command: str) -> list[str]:
    return [f"{command} is blocked for every agent: it would expose secrets from the state in the "
            f"agent's context. Use output or show without -json/-raw, which mask sensitive values; "
            f"if the raw value is needed, the human reads it in their own terminal."]


def tf_options(args: list[str]) -> set[str]:
    """Option names as terraform's Go flag parser reads them: -x, --x, -x=v all give `x`."""
    return {a.lstrip("-").partition("=")[0] for a in args if a.startswith("-") and a not in ("-", "--")}


def tf_positional(args: list[str]) -> str | None:
    return next((a for a in args if not a.startswith("-")), None)


def tf_init_policy(call: GitCall) -> list[str]:
    found = sorted(TF_INIT_STATE_COPY & tf_options(call.args))
    return tf_human_only(f"{call.subcommand} -{found[0]}") if found else []


def tf_state_policy(call: GitCall) -> list[str]:
    sub = tf_positional(call.args)
    if sub in TF_STATE_WRITES:
        return tf_human_only(f"{call.subcommand} {sub}")
    if sub == "pull":
        return tf_secret_read(f"{call.subcommand} pull")
    return []


def tf_workspace_policy(call: GitCall) -> list[str]:
    sub = tf_positional(call.args)
    return tf_human_only(f"{call.subcommand} {sub}") if sub in TF_WORKSPACE_WRITES else []


def tf_masked_read_policy(raw_options: set[str]) -> Callable[[GitCall], list[str]]:
    """output/show mask sensitive values as <sensitive>; -json/-raw print them in plain text."""
    def policy(call: GitCall) -> list[str]:
        found = sorted(raw_options & tf_options(call.args))
        return tf_secret_read(f"{call.subcommand} -{found[0]}") if found else []
    return policy


TF_POLICIES: dict[str, Callable[[GitCall], list[str]]] = {
    "init": tf_init_policy,
    "state": tf_state_policy,
    "workspace": tf_workspace_policy,
    "output": tf_masked_read_policy({"json", "raw"}),
    "show": tf_masked_read_policy({"json"}),
    **{sub: (lambda call: tf_human_only(call.subcommand)) for sub in TF_HUMAN_ONLY},
}


# ---------- in-place editors: sed -i, perl -i ----------

SED_LONG_WITH_VALUE = ("expression", "file", "line-length")


def sed_in_place(args: list[str]) -> bool:
    """Whether sed's options (anywhere before `--`: GNU reads them after the script too) ask -i."""
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--":
            break
        if arg.startswith("--"):
            name, has_value, _ = arg[2:].partition("=")
            if name and "in-place".startswith(name):
                return True
            if not has_value and any(full == name or (len(name) >= 3 and full.startswith(name))
                                     for full in SED_LONG_WITH_VALUE):
                i += 1
        elif arg.startswith("-") and arg != "-":
            for j, ch in enumerate(arg[1:], 1):
                if ch == "i":  # the rest of the word is the backup suffix
                    return True
                if ch in "efl":  # takes a value: the rest of the word, or the next word
                    i += j == len(arg) - 1
                    break
    return False


PERL_ATTACHED_ARG = set("IMmFxCdDV")


def perl_in_place(args: list[str]) -> bool:
    """Whether perl's switches (up to the script or -e code) include -i."""
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "--" or arg == "-" or not arg.startswith("-"):
            break
        if arg.startswith("--"):
            continue
        for j, ch in enumerate(arg[1:], 1):
            if ch == "i":
                return True
            if ch in "eE" or ch in PERL_ATTACHED_ARG:  # the rest of the word is code or an argument
                i += j == len(arg) - 1 and ch in "eEI"
                break
    return False


def inplace_tool(word: str) -> str | None:
    base = word.rsplit("/", 1)[-1]
    return {"sed": "sed", "gsed": "sed", "perl": "perl"}.get(base)


def parse_inplace(words: list[str], cwd: str | None) -> GitCall | None:
    tool = inplace_tool(words[0])
    found = sed_in_place(words[1:]) if tool == "sed" else perl_in_place(words[1:]) if tool == "perl" else False
    return GitCall(f"{tool} -i", words[1:], {}, cwd) if found else None


def inplace_policy(call: GitCall) -> list[str]:
    return [f"{call.subcommand} is blocked for every agent: in-place stream edits are forbidden "
            f"(CLAUDE.md §2: the flags differ between GNU and macOS). Use the Edit tool for the "
            f"change, or an explicit read-modify-write: `sed ... f > f.tmp && mv f.tmp f`. "
            f"sed/perl without -i stay allowed."]


HUMAN_ONLY = ["checkout", "switch", "merge", "rebase", "pull", "commit-tree", "update-ref"]
HUMAN_ONLY_GH = ["gh pr ready", "gh pr merge", "gh release create", "gh repo sync"]
AGENT_BRANCH_ONLY = ["cherry-pick", "revert", "am"]

POLICIES: dict[str, Callable[[GitCall], list[str]]] = {
    "commit": commit_policy,
    "push": push_policy,
    "branch": branch_policy,
    "worktree": worktree_policy,
    "symbolic-ref": symbolic_ref_policy,
    "reset": reset_policy,
    "gh api": gh_api_policy,
    "gh pr create": gh_pr_create_policy,
    "gh pr review": gh_pr_review_policy,
    "sed -i": inplace_policy,
    "perl -i": inplace_policy,
    **{sub: human_only(f"git {sub}") for sub in HUMAN_ONLY},
    **{sub: agent_branch_only(f"git {sub}") for sub in AGENT_BRANCH_ONLY},
    **{cmd: human_only(cmd) for cmd in HUMAN_ONLY_GH},
    **{f"{tool} {sub}": policy for tool in TF_TOOLS for sub, policy in TF_POLICIES.items()},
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


HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def heredoc_feeds_shell(before: str) -> bool:
    """Whether the command receiving a heredoc is bash/sh/zsh without -c: then its body is commands."""
    text = re.split(r"[;&|(){}`]", before)[-1]
    try:
        words, _ = strip_prefixes(shlex.split(text))
    except ValueError:
        return True  # can't tell: keep the body and parse it, as before
    return bool(words) and words[0] in SHELLS and not any(
        w.startswith("-") and "c" in w[1:] for w in words[1:])


def strip_heredocs(command: str) -> str:
    """Drop heredoc bodies (data, not commands) unless a shell reads them. No end delimiter: unchanged."""
    lines = command.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        i += 1
        out.append(line)
        for m in HEREDOC_RE.finditer(line):
            strip_tabs, delimiter = m.group(1) == "-", m.group(3)
            end = next((j for j in range(i, len(lines))
                        if (lines[j].lstrip("\t") if strip_tabs else lines[j]) == delimiter), None)
            if end is None:
                break
            if heredoc_feeds_shell(line[:m.start()]):
                out.extend(lines[i:end + 1])
            i = end + 1
    return "\n".join(out)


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
    targets: dict[str, str] = {}  # -R/--repo/--hostname before the command: another repository
    while i < len(words) and len(positional) < 2:
        w = words[i]
        if w in GH_OPTS_WITH_VALUE:
            targets[w.lstrip("-")] = words[i + 1] if i + 1 < len(words) else ""
            i += 2
            continue
        if w.startswith(("--repo=", "--hostname=")):
            name, _, value = w[2:].partition("=")
            targets[name] = value
        if not w.startswith("-"):
            positional.append(w)
            if positional == ["api"]:  # `gh api [flags] <endpoint>`: its policy reads every arg
                return GitCall("gh api", words[i + 1:], {}, cwd)
        i += 1
    if len(positional) < 2:
        return None
    return GitCall("gh " + " ".join(positional), words[i:], targets, cwd)


def tf_tool(word: str) -> str | None:
    """'terraform' or 'tofu' when the word runs one (bare or a full path), else None."""
    return next((t for t in TF_TOOLS if word == t or word.endswith("/" + t)), None)


def parse_tf(words: list[str], cwd: str | None) -> GitCall | None:
    """`terraform [-chdir=DIR ...] <subcommand> ...` -> GitCall("terraform <subcommand>").
    Global options are always written -opt or -opt=value, so none takes the next word."""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 1
    if i >= len(words):
        return None
    return GitCall(f"{tf_tool(words[0])} {words[i]}", words[i + 1:], {}, cwd)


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
    command = strip_heredocs(command)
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
        elif inplace_tool(head):
            call = parse_inplace(words, cwd)
            if call:
                calls.append(call)
        elif tf_tool(head):
            call = parse_tf(words, cwd)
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
    global IS_SUBAGENT
    IS_SUBAGENT = bool(payload.get("agent_id"))
    command = (payload.get("tool_input") or {}).get("command") or ""
    cwd = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        calls = find_git_calls(command, cwd)
    except ValueError as exc:  # shlex: unbalanced quotes and the like
        text = strip_heredocs(command)
        if re.search(r"\bg(it|h)\b", text) and any(re.search(rf"\b{s}\b", text) for s in POLICIES):
            print(f"git-guard: blocked — could not parse the command ({exc}) and it mentions a "
                  f"guarded git subcommand. Rewrite it so it parses.", file=sys.stderr)
            return 2
        if re.search(r"\b(terraform|tofu)\b", text) and any(
                re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", text) for s in TF_POLICIES):
            print(f"git-guard: blocked — could not parse the command ({exc}) and it mentions a "
                  f"guarded terraform/tofu subcommand. Rewrite it so it parses.", file=sys.stderr)
            return 2
        if re.search(r"\b(g?sed|perl)\b", text) and re.search(r"(?<![\w-])(-[A-Za-z0-9]*i|--i[a-z-]*)", text):
            print(f"git-guard: blocked — could not parse the command ({exc}) and it mentions sed/perl "
                  f"with an in-place flag. Rewrite it so it parses (and use the Edit tool).", file=sys.stderr)
            return 2
        return 0
    problems: list[str] = []
    for call in calls:
        for p in POLICIES[call.subcommand](call):
            if p not in problems:
                problems.append(p)
    if problems:
        print("git-guard: " + "\ngit-guard: ".join(problems), file=sys.stderr)
        return 2
    return 0


sys.exit(main())
PYEOF
