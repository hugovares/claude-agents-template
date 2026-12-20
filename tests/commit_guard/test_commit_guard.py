"""commit-guard.sh, called as Claude Code calls it: JSON on stdin, exit 2 blocks."""
import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPO_ROOT / ".claude" / "hooks" / "commit-guard.sh"
INSTALL = REPO_ROOT / "scripts" / "install.sh"
GUARD_COMMAND = '"$CLAUDE_PROJECT_DIR"/.claude/hooks/commit-guard.sh'


def make_repo(path: Path, branch: str) -> Path:
    """A repo on an unborn `branch` — no commit, checkout or switch needed."""
    subprocess.run(["git", "init", "-q", "-b", branch, str(path)], check=True)
    return path


def detach(repo: Path) -> None:
    (repo / ".git" / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n")


def guard(command: str, cwd: Path, tool: str = "Bash") -> subprocess.CompletedProcess:
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run([str(HOOK)], input=json.dumps(payload), capture_output=True, text=True)


def assert_allowed(result):
    assert (result.returncode, result.stderr) == (0, "")


def assert_blocked(result, *fragments):
    assert result.returncode == 2
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr


@pytest.fixture
def agent_repo(tmp_path):
    return make_repo(tmp_path / "agent", "agent/x")


@pytest.fixture
def main_repo(tmp_path):
    return make_repo(tmp_path / "main", "main")


# ---------- allowed ----------

def test_allowed_simple_commit_on_agent_branch(agent_repo):
    assert_allowed(guard('git commit -m "checkpoint"', agent_repo))


def test_message_that_looks_like_a_flag_is_not_a_flag(agent_repo):
    assert_allowed(guard('git commit -m "-n"', agent_repo))
    assert_allowed(guard('git commit -m "use --amend later"', agent_repo))


# ---------- blocked by branch ----------

@pytest.mark.parametrize("branch", ["main", "feature/x"])
def test_blocked_outside_agent_branches(tmp_path, branch):
    repo = make_repo(tmp_path / "r", branch)
    assert_blocked(guard('git commit -m "wip"', repo),
                   f"current branch is '{branch}'", "only commit on agent/*")


def test_blocked_with_detached_head(agent_repo):
    detach(agent_repo)
    assert_blocked(guard('git commit -m "wip"', agent_repo), "HEAD is detached", "agent/*")


def test_blocked_outside_a_git_repository(tmp_path):
    assert_blocked(guard('git commit -m "wip"', tmp_path), "not inside a git repository")


# ---------- blocked on every branch, including agent/* ----------

@pytest.mark.parametrize("command,fragment", [
    ("git commit --amend", "--amend is blocked"),
    ("git commit --amen", "--amend is blocked"),
    ('git commit --no-verify -m "wip"', "--no-verify/-n is blocked"),
    ('git commit -n -m "wip"', "--no-verify/-n is blocked"),
    ('git commit -anm "wip"', "--no-verify/-n is blocked"),
    ('git -c core.hooksPath=/dev/null commit -m "wip"', "core.hooksPath"),
])
def test_blocked_on_agent_branch(agent_repo, command, fragment):
    assert_blocked(guard(command, agent_repo), fragment)


# ---------- detected in other forms ----------

@pytest.mark.parametrize("command", [
    'git -c user.name=x commit -m "wip"',
    'git -C . commit -m "wip"',
    'git add -A && git commit -m "wip"',
    'git add -A; git commit -m "wip"',
    'git status || git commit -m "wip"',
    'true | git commit -m "wip"',
    'git add -A\ngit commit -m "wip"',
    '/usr/bin/git commit -m "wip"',
    'GIT_AUTHOR_NAME=x git commit -m "wip"',
    'bash -c "git commit -m wip"',
    'echo "$(git commit -m wip)"',
])
def test_detected_forms_are_blocked_on_main(main_repo, command):
    assert_blocked(guard(command, main_repo), "current branch is 'main'")


@pytest.mark.parametrize("command", [
    'git add -A && git commit -m "wip"',
    'git -c user.name=x commit -m "wip"',
    'git -C . commit -m "wip"',
])
def test_detected_forms_are_allowed_on_agent_branch(agent_repo, command):
    assert_allowed(guard(command, agent_repo))


def test_branch_is_read_from_the_repo_git_runs_in(agent_repo, main_repo):
    assert_blocked(guard(f'git -C {main_repo} commit -m "wip"', agent_repo), "'main'")
    assert_blocked(guard(f'cd {main_repo} && git commit -m "wip"', agent_repo), "'main'")
    assert_allowed(guard(f'git -C {agent_repo} commit -m "wip"', main_repo))


def test_unresolvable_repo_is_blocked(agent_repo):
    assert_blocked(guard('git --git-dir=/elsewhere/.git commit -m "wip"', agent_repo), "--git-dir")
    assert_blocked(guard('GIT_DIR=/elsewhere/.git git commit -m "wip"', agent_repo), "GIT_DIR")


def test_unparseable_command_mentioning_git_commit_is_blocked(agent_repo):
    assert_blocked(guard('git commit -m "unbalanced', agent_repo), "could not parse")


# ---------- not affected ----------

@pytest.mark.parametrize("command", [
    "git status",
    "git diff",
    "git log --oneline -5",
    "git log --grep=commit",
    'echo "remember to commit this later"',
    "echo git commit",
    "echo 'run `git commit` later'",  # single quotes: the shell doesn't substitute
])
def test_not_affected_on_main(main_repo, command):
    assert_allowed(guard(command, main_repo))


def test_other_tools_are_not_affected(main_repo):
    assert_allowed(guard("git commit -m wip", main_repo, tool="Write"))


# ---------- install.sh merges the hook once ----------

def test_install_twice_keeps_project_hook_and_registers_guard_once(tmp_path):
    (tmp_path / ".claude").mkdir()
    own_hook = {"matcher": "Write", "hooks": [{"type": "command", "command": "./format.sh"}]}
    (tmp_path / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"PreToolUse": [own_hook]}}), encoding="utf-8")
    for _ in range(2):
        subprocess.run(["bash", str(INSTALL), str(tmp_path)], check=True, capture_output=True)
    settings = json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))
    commands = [h["command"] for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]]
    assert commands.count("./format.sh") == 1
    assert commands.count(GUARD_COMMAND) == 1
    assert own_hook in settings["hooks"]["PreToolUse"]
    assert "Bash(git commit *)" not in settings["permissions"]["deny"]  # template no longer adds it
    assert (tmp_path / ".claude" / "hooks" / "commit-guard.sh").stat().st_mode & 0o111
