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


GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def commit(repo: Path, message: str = "x") -> None:
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, env=GIT_ENV)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", message], check=True, env=GIT_ENV)


def write_card(repo: Path, card: str, status: str = "todo", questions: str = "",
               deps: tuple[str, ...] = ()) -> Path:
    """cards/<card>-x.md with just what the hook reads; not committed."""
    (repo / "cards").mkdir(exist_ok=True)
    path = repo / "cards" / f"{card}-x.md"
    dep_lines = "depends_on:\n" + "".join(f"  - {d}\n" for d in deps) if deps else "depends_on: []\n"
    path.write_text(f"---\nid: {card}\ntitle: T\nstatus: {status}\nrelease: R1\n{dep_lines}---\n\n"
                    f"## Context\nc\n\n## Open questions\n{questions}\n")
    return path


def ready_repo(tmp_path: Path, card: str = "CAT-002") -> Path:
    """A repo on agent/<card> with a committed ready card."""
    repo = make_repo(tmp_path / "r", f"agent/{card}")
    write_card(repo, card)
    commit(repo, "add card")
    return repo


LOG_HEADING = "## 2026-12-21 14:05 -03:00 — CAT-002"


def log_entry(outcome: str, heading: str = LOG_HEADING) -> str:
    return (f"{heading}\n- Done: part\n- Blocked: which provider for Pix? human decision pending\n"
            f"- Next: ask the human\n- Metrics:\n  - card: CAT-002\n  - outcome: {outcome}\n\n")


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
    repo = ready_repo(tmp_path)
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def test_card_id_with_suffix(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/INFRA-001")
    assert_blocked(run(repo, "/orchestrate INFRA-001-b2"), "INFRA-001-b2")
    on_branch = make_repo(tmp_path / "s", "agent/INFRA-001-b2")
    write_card(on_branch, "INFRA-001-b2")
    commit(on_branch)
    assert_allowed(run(on_branch, "/orchestrate INFRA-001-b2"))


def test_text_after_the_card_id_and_surrounding_whitespace(tmp_path):
    repo = make_repo(tmp_path / "r", "main")
    assert_blocked(run(repo, "  /orchestrate   CAT-002 resume the pagination\nwork  "), "CAT-002")
    on_branch = ready_repo(tmp_path / "s")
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


def blocked_reason(result: subprocess.CompletedProcess) -> str:
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert result.stderr.startswith("card-branch-guard: /orchestrate CAT-002 was not sent")
    assert "fresh Claude Code session" in result.stderr
    return result.stderr


def test_ready_card_passes(tmp_path):
    assert_allowed(run(ready_repo(tmp_path), "/orchestrate CAT-002"))


def test_branch_check_runs_before_readiness(tmp_path):
    repo = make_repo(tmp_path / "r", "main")
    write_card(repo, "CAT-002", status="done")
    commit(repo)
    assert_blocked(run(repo, "/orchestrate CAT-002"), "CAT-002")  # the git switch message, not "done"


def test_missing_card_file_is_blocked(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    assert "no readable card file for CAT-002" in blocked_reason(run(repo, "/orchestrate CAT-002"))


@pytest.mark.parametrize("status", ["done", "blocked"])
def test_done_or_blocked_card_is_blocked(tmp_path, status):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", status=status)
    assert f"has status '{status}'" in blocked_reason(run(repo, "/orchestrate CAT-002"))


def test_in_progress_card_is_ready(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", status="in_progress")
    assert_allowed(run(repo, "/orchestrate CAT-002"))


@pytest.mark.parametrize("status", ["todo", "in_progress"])
@pytest.mark.parametrize("question", ["- Buy GitHub Pro for the repo?", "- [ ] Which provider?", "just a sentence"])
def test_open_question_is_blocked_and_quoted(tmp_path, status, question):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", status=status, questions=question)
    message = blocked_reason(run(repo, "/orchestrate CAT-002"))
    assert f"    {question}" in message
    assert "edit the card" in message and "git commit" in message


@pytest.mark.parametrize("questions", ["- [x] Which provider? GitHub.", "- [X] Which provider? GitHub.", ""])
def test_checked_or_no_questions_pass(tmp_path, questions):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", questions=questions)
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def test_continuation_line_under_checked_item_counts_as_open(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", questions="- [x] Which provider?\n  GitHub, see notes.")
    assert "    GitHub, see notes." in blocked_reason(run(repo, "/orchestrate CAT-002"))


def test_html_comment_counts_as_open(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", questions="<!-- none yet -->")
    assert "<!-- none yet -->" in blocked_reason(run(repo, "/orchestrate CAT-002"))


@pytest.mark.parametrize("dep_status", ["todo", "in_progress", "blocked"])
def test_dependency_not_done_is_blocked(tmp_path, dep_status):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", deps=("CAT-001",))
    write_card(repo, "CAT-001", status=dep_status)
    assert f"dependency CAT-001 is {dep_status}" in blocked_reason(run(repo, "/orchestrate CAT-002"))


def test_missing_dependency_is_blocked_and_done_dependency_passes(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", deps=("CAT-001",))
    assert "dependency CAT-001 does not exist" in blocked_reason(run(repo, "/orchestrate CAT-002"))
    write_card(repo, "CAT-001", status="done")
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def pending_repo(tmp_path: Path, outcome: str = "blocked-on-human-decision") -> Path:
    """Card and a blocked entry added together by one 'wip' commit that also edits the card."""
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    card = write_card(repo, "CAT-002")
    commit(repo, "add card")
    card.write_text(card.read_text().replace("status: todo", "status: in_progress"))  # wip frontmatter edit
    (repo / "SESSION_LOG.md").write_text("# Session Log\n\n" + log_entry(outcome))
    commit(repo, "wip")
    return repo


def test_blocked_entry_added_with_a_card_edit_in_the_same_commit_still_blocks(tmp_path):
    repo = pending_repo(tmp_path)
    message = blocked_reason(run(repo, "/orchestrate CAT-002"))
    assert "blocked-on-human-decision" in message
    assert "- Blocked: which provider for Pix? human decision pending" in message
    assert LOG_HEADING in message


def test_a_later_commit_on_the_card_unblocks(tmp_path):
    repo = pending_repo(tmp_path)
    card = repo / "cards" / "CAT-002-x.md"
    card.write_text(card.read_text().replace("c\n", "c\nDecision: use Pagar.me.\n", 1))
    commit(repo, "decide")
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def test_uncommitted_card_edit_does_not_unblock(tmp_path):
    repo = pending_repo(tmp_path)
    card = repo / "cards" / "CAT-002-x.md"
    card.write_text(card.read_text().replace("c\n", "c\nDecision: use Pagar.me.\n", 1))
    blocked_reason(run(repo, "/orchestrate CAT-002"))


def test_later_commit_on_another_file_does_not_unblock(tmp_path):
    repo = pending_repo(tmp_path)
    (repo / "other.txt").write_text("x")
    commit(repo, "unrelated")
    blocked_reason(run(repo, "/orchestrate CAT-002"))


def test_non_blocked_outcome_and_other_cards_entries_are_ignored(tmp_path):
    repo = pending_repo(tmp_path, outcome="done")
    assert_allowed(run(repo, "/orchestrate CAT-002"))
    other = make_repo(tmp_path / "o", "agent/CAT-002")
    write_card(other, "CAT-002")
    (other / "SESSION_LOG.md").write_text("# Log\n\n" + log_entry("blocked-on-human-decision").replace("CAT-002", "CAT-009"))
    commit(other)
    assert_allowed(run(other, "/orchestrate CAT-002"))


def test_only_the_last_entry_for_the_card_counts(tmp_path):
    repo = pending_repo(tmp_path)
    later = log_entry("done", "## 2026-12-22 09:00 -03:00 — CAT-002")
    (repo / "SESSION_LOG.md").write_text((repo / "SESSION_LOG.md").read_text() + later)
    commit(repo, "second entry")
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def test_uncommitted_entry_falls_back_to_heading_time_vs_card_commit(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002")
    env = {**GIT_ENV, "GIT_COMMITTER_DATE": "2026-12-21T16:00:00+00:00", "GIT_AUTHOR_DATE": "2026-12-21T16:00:00+00:00"}
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, env=env)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "card"], check=True, env=env)
    # 14:05 -03:00 is 17:05 UTC, later than the 16:00 UTC card commit: still pending
    (repo / "SESSION_LOG.md").write_text(log_entry("blocked-on-human-decision"))
    blocked_reason(run(repo, "/orchestrate CAT-002"))
    # 12:00 -03:00 is 15:00 UTC, earlier than the card commit: answered
    (repo / "SESSION_LOG.md").write_text(log_entry("blocked-on-human-decision",
                                                   "## 2026-12-21 12:00 -03:00 — CAT-002"))
    assert_allowed(run(repo, "/orchestrate CAT-002"))


def fake_project_python(project: Path, body: str) -> None:
    py = project / ".venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n" + body)
    py.chmod(0o755)


def run_with_project(repo: Path, project: Path) -> subprocess.CompletedProcess:
    payload = json.dumps({"prompt": "/orchestrate CAT-002", "cwd": str(repo)})
    return run_raw(payload, repo, project_dir=project)


def test_missing_yaml_fails_open_with_a_visible_message(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    write_card(repo, "CAT-002", questions="- open?")  # would block if the check could run
    project = tmp_path / "proj"
    # the project's python, with yaml made unimportable, reading the script from stdin
    fake_project_python(project, 'exec python3 -c \'import sys; sys.modules["yaml"] = None; '
                                 'exec(compile(sys.stdin.read(), "hook", "exec"))\' "$@"\n')
    result = run_with_project(repo, project)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    message = json.loads(result.stdout)["systemMessage"]
    assert "readiness check skipped for CAT-002" in message and ".venv/bin/python" in message
    assert "prompt was allowed" in message
    assert "'yaml'" in message and "install.sh" not in message


def test_missing_card_readiness_script_says_to_rerun_install(tmp_path):
    # a copy of the hook whose scripts/ folder has no card_readiness.py
    hooks = tmp_path / "proj" / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    (tmp_path / "proj" / "scripts").mkdir()
    hook = hooks / HOOK.name
    hook.write_text(HOOK.read_text())
    hook.chmod(0o755)
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    payload = json.dumps({"prompt": "/orchestrate CAT-002", "cwd": str(repo)})
    result = subprocess.run([str(hook)], input=payload, capture_output=True, text=True, cwd=repo, env=hook_env())
    assert result.returncode == 0 and result.stderr == ""
    message = json.loads(result.stdout)["systemMessage"]
    assert "re-run the template's scripts/install.sh" in message and "venv" not in message


def test_project_venv_python_is_preferred(tmp_path):
    repo = make_repo(tmp_path / "r", "agent/CAT-002")
    project = tmp_path / "proj"
    marker = tmp_path / "used"
    fake_project_python(project, f'echo used > "{marker}"\nexec python3 "$@"\n')
    run_with_project(repo, project)
    assert marker.read_text() == "used\n"


def test_hook_is_registered_once_for_user_prompt_submit():
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text())
    commands = [h["command"] for group in settings["hooks"]["UserPromptSubmit"] for h in group["hooks"]]
    assert commands == ['"$CLAUDE_PROJECT_DIR"/.claude/hooks/card-branch-guard.sh']


def test_hook_is_executable():
    assert os.access(HOOK, os.X_OK)
