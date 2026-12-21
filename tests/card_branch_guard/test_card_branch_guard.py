"""card-branch-guard.sh, called as Claude Code calls a UserPromptSubmit hook: JSON on stdin,
exit 2 + stderr blocks the prompt and shows the message to the human."""
import json
import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPO_ROOT / ".claude" / "hooks" / "card-branch-guard.sh"


def make_repo(path: Path, branch: str) -> Path:
    """A repo on an unborn `branch` — no commit, checkout or switch needed."""
    subprocess.run(["git", "init", "-q", "-b", branch, str(path)], check=True)
    return path


def hook_env(project_dir: Path | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if project_dir is not None:
        env["CLAUDE_PROJECT_DIR"] = str(project_dir)
    return env


def run_raw(stdin: str, cwd: Path, project_dir: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(HOOK)], input=stdin, capture_output=True, text=True,
                          cwd=cwd, env=hook_env(project_dir))


def run(repo: Path, prompt: str) -> subprocess.CompletedProcess:
    payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(repo),
               "session_id": "s", "transcript_path": "/dev/null", "permission_mode": "default"}
    return run_raw(json.dumps(payload), repo)


def assert_allowed(result: subprocess.CompletedProcess) -> None:
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout == ""  # UserPromptSubmit stdout would be added to Claude's context


def assert_blocked(result: subprocess.CompletedProcess, card: str) -> None:
    assert result.returncode == 2
    assert result.stderr.startswith("card-branch-guard: ")
    assert f"git switch main && git pull --ff-only && git switch -c agent/{card}" in result.stderr


@pytest.mark.parametrize("branch", ["main", "agent/CAT-001", "agent/cat-002", "feature/CAT-002", "agent/CAT-002-b"])
def test_orchestrate_card_on_another_branch_is_blocked(tmp_path, branch):
    repo = make_repo(tmp_path / "r", branch)
    result = run(repo, "/orchestrate CAT-002")
    assert_blocked(result, "CAT-002")
    assert f"but this is '{branch}'" in result.stderr


def test_orchestrate_card_on_its_branch_passes(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def test_card_id_with_suffix(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/INFRA-001")
    assert_blocked(run(repo, "/orchestrate INFRA-001-b2"), "INFRA-001-b2")
    on_branch = make_repo(tmp_path / "s", "agent/INFRA-001-b2")
    assert_allowed(run(on_branch, "/orchestrate INFRA-001-b2"))


def test_text_after_the_card_id_and_surrounding_whitespace(tmp_path):
    repo = make_repo(tmp_path / "r", "main")
    assert_blocked(run(repo, "  /orchestrate   CAT-002 resume the pagination\nwork  "), "CAT-002")
    on_branch = make_repo(tmp_path / "s", "agent/CAT-002")
    assert_allowed(run(on_branch, "/orchestrate CAT-002\nresume"))


def test_message_gives_plain_git_commands_including_existing_branch(tmp_path):
    repo = make_repo(tmp_path / "r", "main")
    message = run(repo, "/orchestrate CAT-002").stderr
    assert "\n  git switch main && git pull --ff-only && git switch -c agent/CAT-002\n" in message
    assert "\n  git switch agent/CAT-002\n" in message
    assert "committed or stashed" in message
    assert "fresh Claude Code session" in message


def test_detached_head_is_blocked(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    git = ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    sha = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run([*git, "update-ref", "--no-deref", "HEAD", sha], check=True)  # detach without checkout
    result = run(repo, "/orchestrate CAT-002")
    assert_blocked(result, "CAT-002")
    assert "a detached HEAD" in result.stderr


@pytest.mark.parametrize("prompt", [
    "implement CAT-002",
    "please /orchestrate CAT-002",          # doesn't start with it
    "/orchestrate",
    "/orchestrate implement a new validation on the 'name' field.",
    "/orchestrate cat-002",                 # not a card ID (lowercase)
    "/orchestrate CAT002",
    "/orchestrateCAT-002",
    "/orchestrated CAT-002",
    "/discovery CAT-002",
    "",
])
def test_other_prompts_pass(tmp_path, prompt):
    repo = make_repo(tmp_path / "r", "main")
    assert_allowed(run(repo, prompt))


def test_outside_a_git_repository_passes(tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    assert_allowed(run(folder, "/orchestrate CAT-002"))


@pytest.mark.parametrize("stdin", ["not json /orchestrate CAT-002", "[\"/orchestrate CAT-002\"]",
                                   '{"prompt": 42, "x": "/orchestrate"}', '{"x": "/orchestrate CAT-002"}'])
def test_unparseable_input_fails_open(tmp_path, stdin):
    repo = make_repo(tmp_path / "r", "main")
    assert_allowed(run_raw(stdin, repo))


def test_cwd_missing_falls_back_to_project_dir(tmp_path):
    repo = make_repo(tmp_path / "r", "main")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    result = run_raw(json.dumps({"prompt": "/orchestrate CAT-002"}), elsewhere, project_dir=repo)
    assert_blocked(result, "CAT-002")


def test_hook_is_registered_once_for_user_prompt_submit():
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text())
    commands = [h["command"] for group in settings["hooks"]["UserPromptSubmit"] for h in group["hooks"]]
    assert commands == ['"$CLAUDE_PROJECT_DIR"/.claude/hooks/card-branch-guard.sh']


def test_hook_is_executable():
    assert os.access(HOOK, os.X_OK)
