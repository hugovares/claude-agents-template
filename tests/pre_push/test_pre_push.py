"""scripts/git-hooks/pre-push, run by git itself on real pushes to a temporary bare remote.

gitleaks is replaced by a stand-in on PATH (FAKE_GITLEAKS) so the suite doesn't depend on it
being installed: the stand-in runs the same `git log -p <log-opts>` gitleaks runs, records the
options it got, and reports a "secret" when the diff contains SECRET_MARKER. One test runs the
real gitleaks when it is installed.
"""
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPO_ROOT / "scripts" / "git-hooks" / "pre-push"
SECRET_MARKER = "FAKE-SECRET-0123"
FAKE_GITLEAKS = f"""#!/usr/bin/env bash
# Stand-in for gitleaks: `git log -p` over --log-opts, exit 3 when the diff has the marker.
opts="" exit_code=1 target=.
while [ $# -gt 0 ]; do
  case $1 in
    --log-opts=*) opts="${{1#--log-opts=}}" ;;
    --exit-code) exit_code=$2; shift ;;
    git|--no-banner|--redact) ;;
    *) target=$1 ;;
  esac
  shift
done
printf '%s\\n' "$opts" >> "$GITLEAKS_LOG"
[ -n "${{GITLEAKS_FAIL:-}}" ] && exit 1
if git -C "$target" log -p $opts | grep -q '{SECRET_MARKER}'; then
  echo "Finding: REDACTED" >&2; exit "$exit_code"
fi
exit 0
"""


def git(repo: Path, *args: str, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=check)


def commit(repo: Path, name: str, content: str) -> str:
    (repo / name).write_text(content)
    git(repo, "add", name)
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", f"add {name}")
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def tool_dir(tmp_path: Path, with_gitleaks: bool) -> Path:
    """PATH with only what the hook and git need, so a real gitleaks elsewhere can't leak in."""
    bin_dir = tmp_path / ("bin" if with_gitleaks else "bin-no-gitleaks")
    bin_dir.mkdir()
    for tool in ("git", "bash", "sh", "env", "grep", "cat"):
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)
    if with_gitleaks:
        fake = bin_dir / "gitleaks"
        fake.write_text(FAKE_GITLEAKS)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return bin_dir


class Clone:
    def __init__(self, tmp_path: Path):
        self.remote = tmp_path / "remote.git"
        self.path = tmp_path / "clone"
        self.log = tmp_path / "gitleaks.log"
        self.log.write_text("")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.path)], check=True)
        git(self.path, "remote", "add", "origin", str(self.remote))
        self.base = commit(self.path, "README.md", "base\n")
        # Seed the remote's main without the hook (as if it existed before), then install it.
        git(self.path, "push", "-q", "origin", "main")
        hook = self.path / ".git" / "hooks" / "pre-push"
        shutil.copy(HOOK, hook)
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
        git(self.path, "switch", "-q", "-c", "agent/x")
        self.env_with = {**os.environ, "PATH": str(tool_dir(tmp_path, True)), "GITLEAKS_LOG": str(self.log)}
        self.env_without = {**os.environ, "PATH": str(tool_dir(tmp_path, False)), "GITLEAKS_LOG": str(self.log)}

    def push(self, *args: str, gitleaks: bool = True, **env) -> subprocess.CompletedProcess:
        base_env = self.env_with if gitleaks else self.env_without
        return git(self.path, "push", *args, env={**base_env, **env}, check=False)

    def remote_has(self, ref: str) -> bool:
        return git(self.remote, "rev-parse", "-q", "--verify", ref, check=False).returncode == 0

    def scanned(self) -> list[str]:
        return self.log.read_text().splitlines()


@pytest.fixture
def clone(tmp_path):
    return Clone(tmp_path)


def test_clean_agent_branch_is_pushed_after_scanning_only_its_new_commits(clone):
    new = commit(clone.path, "a.txt", "hello\n")
    result = clone.push("-u", "origin", "agent/x")
    assert result.returncode == 0, result.stderr
    assert clone.remote_has("refs/heads/agent/x")
    assert clone.scanned() == [f"{new} --not --remotes=origin"]


def test_second_push_scans_remote_to_local_range(clone):
    first = commit(clone.path, "a.txt", "one\n")
    assert clone.push("-u", "origin", "agent/x").returncode == 0
    second = commit(clone.path, "b.txt", "two\n")
    result = clone.push("origin", "agent/x")
    assert result.returncode == 0, result.stderr
    assert clone.scanned()[-1] == f"{first}..{second}"


def test_secret_in_a_commit_refuses_the_push(clone):
    commit(clone.path, "config.env", f"TOKEN={SECRET_MARKER}\n")
    commit(clone.path, "later.txt", "unrelated\n")
    result = clone.push("-u", "origin", "agent/x")
    assert result.returncode != 0
    assert "gitleaks found a secret in the commits for refs/heads/agent/x" in result.stderr
    assert not clone.remote_has("refs/heads/agent/x")


def test_secret_already_on_the_remote_is_not_rescanned(clone):
    """Only commits being sent are checked: an old secret already on the remote doesn't block."""
    git(clone.path, "switch", "-q", "main")
    commit(clone.path, "old.env", f"TOKEN={SECRET_MARKER}\n")
    git(clone.path, "push", "-q", "--no-verify", "origin", "main")  # history from before the hook
    git(clone.path, "switch", "-q", "-c", "agent/y")
    new = commit(clone.path, "a.txt", "clean\n")
    result = clone.push("-u", "origin", "agent/y")
    assert result.returncode == 0, result.stderr
    assert clone.scanned() == [f"{new} --not --remotes=origin"]


@pytest.mark.parametrize("refspec", ["agent/x:main", "HEAD:main", "HEAD:refs/heads/main"])
def test_push_to_main_is_refused_even_when_clean(clone, refspec):
    commit(clone.path, "a.txt", "clean\n")
    result = clone.push("origin", refspec)
    assert result.returncode != 0
    assert "refusing to push to main" in result.stderr
    assert git(clone.remote, "rev-parse", "main").stdout.strip() == clone.base


def test_push_from_main_itself_is_refused(clone):
    git(clone.path, "switch", "-q", "main")
    commit(clone.path, "a.txt", "clean\n")
    result = clone.push("origin", "main")
    assert result.returncode != 0
    assert "refusing to push to main" in result.stderr


def test_deleting_main_is_refused(clone):
    result = clone.push("origin", ":main")
    assert result.returncode != 0
    assert "refusing to push to main" in result.stderr
    assert clone.remote_has("refs/heads/main")


def test_remote_default_branch_other_than_main_is_protected_too(clone):
    git(clone.path, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    commit(clone.path, "a.txt", "clean\n")
    result = clone.push("origin", "agent/x:trunk")
    assert result.returncode != 0
    assert "refusing to push to trunk" in result.stderr


def test_missing_gitleaks_refuses_with_install_hint(clone):
    commit(clone.path, "a.txt", "clean\n")
    result = clone.push("-u", "origin", "agent/x", gitleaks=False)
    assert result.returncode != 0
    assert "gitleaks is not installed" in result.stderr
    assert "brew install gitleaks" in result.stderr
    assert not clone.remote_has("refs/heads/agent/x")


def test_gitleaks_error_refuses(clone):
    commit(clone.path, "a.txt", "clean\n")
    result = clone.push("-u", "origin", "agent/x", GITLEAKS_FAIL="1")
    assert result.returncode != 0
    assert "gitleaks failed while scanning" in result.stderr


def test_deleting_another_branch_needs_no_scan(clone):
    commit(clone.path, "a.txt", "clean\n")
    assert clone.push("-u", "origin", "agent/x").returncode == 0
    result = clone.push("origin", ":agent/x", gitleaks=False)
    assert result.returncode == 0, result.stderr
    assert not clone.remote_has("refs/heads/agent/x")


def run_hook(clone: Clone, stdin: str) -> subprocess.CompletedProcess:
    """The hook called directly, as git calls it: <remote> <url>, one line per ref on stdin."""
    hook = clone.path / ".git" / "hooks" / "pre-push"
    return subprocess.run([str(hook), "origin", str(clone.remote)], input=stdin, capture_output=True,
                          text=True, cwd=clone.path, env=clone.env_with)


def test_unreadable_range_is_refused_not_passed_to_gitleaks(clone):
    """gitleaks exits 0 on a range it can't read: the hook must refuse before calling it."""
    head = git(clone.path, "rev-parse", "HEAD").stdout.strip()
    unknown = "1" * 40
    result = run_hook(clone, f"refs/heads/agent/x {head} refs/heads/agent/x {unknown}\n")
    assert result.returncode != 0
    assert "can't read the commits to send" in result.stderr
    assert clone.scanned() == []


def test_nothing_new_to_send_skips_the_scan(clone):
    result = run_hook(clone, f"refs/heads/agent/x {clone.base} refs/heads/agent/x {clone.base}\n")
    assert result.returncode == 0, result.stderr
    assert clone.scanned() == []


def test_sha256_style_zero_ids_are_recognized(clone):
    head = git(clone.path, "rev-parse", "HEAD").stdout.strip()
    result = run_hook(clone, f"(delete) {'0' * 64} refs/heads/main {head}\n")
    assert result.returncode != 0 and "refusing to push to main" in result.stderr


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="real gitleaks not installed")
def test_real_gitleaks_finds_a_secret_in_the_commits_sent(clone, tmp_path):
    # An AWS-style access key id that gitleaks' default rules detect (not a real key).
    commit(clone.path, "creds.env", "AWS_ACCESS_KEY_ID=AKIAZ3MSJV4WT5LQ7NHB\n")
    env = {**os.environ, "GITLEAKS_LOG": str(clone.log)}
    result = git(clone.path, "push", "-u", "origin", "agent/x", env=env, check=False)
    assert result.returncode != 0
    assert "gitleaks found a secret" in result.stderr
    assert "AKIAZ3MSJV4WT5LQ7NHB" not in result.stderr  # --redact
    assert not clone.remote_has("refs/heads/agent/x")
