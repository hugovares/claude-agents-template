import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "install.sh"
REQ_WARNING = "requirements-dev.txt already exists"


def install(target: Path, *flags: str) -> subprocess.CompletedProcess:
    """Run install.sh with stdin closed, as an agent or CI does: it must never wait for an answer."""
    result = subprocess.run(["bash", str(SCRIPT), *flags, str(target)], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=120)
    assert result.returncode == 0, result.stderr
    return result


def pycache_lines(target: Path) -> list[str]:
    return [l for l in (target / ".gitignore").read_text().splitlines() if l.strip() == "__pycache__/"]


def test_fresh_install_copies_requirements_and_ignores_pycache(tmp_path):
    result = install(tmp_path)
    assert (tmp_path / "requirements-dev.txt").read_text() == (REPO_ROOT / "requirements-dev.txt").read_text()
    assert REQ_WARNING not in result.stdout + result.stderr
    assert pycache_lines(tmp_path) == ["__pycache__/"]


def test_reinstall_is_silent_about_identical_requirements_and_does_not_duplicate(tmp_path):
    install(tmp_path)
    result = install(tmp_path)
    assert REQ_WARNING not in result.stdout + result.stderr
    assert "added __pycache__/" not in result.stdout
    assert pycache_lines(tmp_path) == ["__pycache__/"]


def test_project_owned_requirements_still_warns_and_is_kept(tmp_path):
    (tmp_path / "requirements-dev.txt").write_text("pytest==8.0.0\n")
    result = install(tmp_path)
    assert REQ_WARNING in result.stderr
    assert (tmp_path / "requirements-dev.txt").read_text() == "pytest==8.0.0\n"


def test_existing_gitignore_without_trailing_newline_is_appended_once(tmp_path):
    (tmp_path / ".gitignore").write_text("node_modules/\n.env")
    install(tmp_path)
    install(tmp_path)
    assert (tmp_path / ".gitignore").read_text() == "node_modules/\n.env\n__pycache__/\n"


def test_session_metrics_script_is_installed_executable(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "session-metrics.py"
    assert script.read_text() == (REPO_ROOT / "scripts" / "session-metrics.py").read_text()
    assert script.stat().st_mode & 0o111
    log = tmp_path / "SESSION_LOG.md"
    result = subprocess.run([sys.executable, str(script), str(log), "--csv"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0].startswith("date,topic,card,")


def test_check_session_log_script_is_installed_executable_and_runs(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "check-session-log.py"
    assert script.read_text() == (REPO_ROOT / "scripts" / "check-session-log.py").read_text()
    assert script.stat().st_mode & 0o111
    result = subprocess.run([sys.executable, str(script), str(tmp_path / "SESSION_LOG.md")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr  # a fresh log has no entry yet


def test_qa_checkout_script_is_installed_executable(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "qa-checkout.sh"
    assert script.read_text() == (REPO_ROOT / "scripts" / "qa-checkout.sh").read_text()
    assert script.stat().st_mode & 0o111


def test_session_tokens_script_is_installed_executable_and_runs(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "session-tokens.py"
    assert script.read_text() == (REPO_ROOT / "scripts" / "session-tokens.py").read_text()
    assert script.stat().st_mode & 0o111
    result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "--session" in result.stdout


def test_old_orchestrator_agent_is_removed_and_orchestrate_skill_installed(tmp_path):
    old_agent = tmp_path / ".claude" / "agents" / "orchestrator-architect.md"
    old_agent.parent.mkdir(parents=True)
    old_agent.write_text("---\nname: orchestrator-architect\n---\n")
    result = install(tmp_path)
    assert not old_agent.exists()
    assert "removed .claude/agents/orchestrator-architect.md" in result.stdout
    skill_src = REPO_ROOT / ".claude" / "skills" / "orchestrate"
    skill_dst = tmp_path / ".claude" / "skills" / "orchestrate"
    expected = sorted(p.relative_to(skill_src) for p in skill_src.rglob("*.md"))
    assert expected and sorted(p.relative_to(skill_dst) for p in skill_dst.rglob("*.md")) == expected
    for rel in expected:
        assert (skill_dst / rel).read_text() == (skill_src / rel).read_text()
    assert (tmp_path / ".claude" / "agents" / "backend-architect.md").exists()


def test_fresh_install_does_not_mention_orchestrator_removal(tmp_path):
    result = install(tmp_path)
    assert "orchestrator-architect" not in result.stdout
    assert not (tmp_path / ".claude" / "agents" / "orchestrator-architect.md").exists()


def test_session_log_template_is_always_overwritten_but_the_log_is_not(tmp_path):
    result = install(tmp_path)
    template = tmp_path / "SESSION_LOG.md.template"
    log = tmp_path / "SESSION_LOG.md"
    expected = (REPO_ROOT / "SESSION_LOG.md.template").read_text()
    assert template.read_text() == expected
    assert "copied SESSION_LOG.md.template" in result.stdout
    template.write_text("old template\n")
    log.write_text("# project log\n## 2026-12-20 10:00 — CAT-001\n")
    result = install(tmp_path)
    assert template.read_text() == expected
    assert "always overwritten" in result.stdout
    assert log.read_text() == "# project log\n## 2026-12-20 10:00 — CAT-001\n"
    assert "SESSION_LOG.md already exists" in result.stdout


DELEGATION_COMMAND = '"$CLAUDE_PROJECT_DIR"/.claude/hooks/delegation-guard.sh'
GIT_GUARD_COMMAND = '"$CLAUDE_PROJECT_DIR"/.claude/hooks/git-guard.sh'


def pre_tool_use(target: Path) -> list[tuple[str, str]]:
    settings = json.loads((target / ".claude" / "settings.json").read_text())
    return [(g["matcher"], h["command"]) for g in settings["hooks"]["PreToolUse"] for h in g["hooks"]]


def test_fresh_install_registers_delegation_guard_executable(tmp_path):
    install(tmp_path)
    assert ("Edit|Write|MultiEdit|NotebookEdit", DELEGATION_COMMAND) in pre_tool_use(tmp_path)
    assert (tmp_path / ".claude" / "hooks" / "delegation-guard.sh").stat().st_mode & 0o111


def test_existing_settings_gain_delegation_guard_once_and_keep_own_hooks(tmp_path):
    (tmp_path / ".claude").mkdir()
    own = {"matcher": "Write", "hooks": [{"type": "command", "command": "./format.sh"}]}
    old = {"matcher": "Bash", "hooks": [{"type": "command", "command": GIT_GUARD_COMMAND}]}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [own, old]}}))
    install(tmp_path)
    install(tmp_path)
    hooks = pre_tool_use(tmp_path)
    assert hooks.count(("Edit|Write|MultiEdit|NotebookEdit", DELEGATION_COMMAND)) == 1
    assert [c for _, c in hooks].count(GIT_GUARD_COMMAND) == 1
    assert ("Write", "./format.sh") in hooks


CARD_BRANCH_COMMAND = '"$CLAUDE_PROJECT_DIR"/.claude/hooks/card-branch-guard.sh'


def user_prompt_submit(target: Path) -> list[str]:
    settings = json.loads((target / ".claude" / "settings.json").read_text())
    return [h["command"] for g in settings["hooks"]["UserPromptSubmit"] for h in g["hooks"]]


def test_fresh_install_registers_card_branch_guard_executable(tmp_path):
    install(tmp_path)
    assert user_prompt_submit(tmp_path) == [CARD_BRANCH_COMMAND]
    assert (tmp_path / ".claude" / "hooks" / "card-branch-guard.sh").stat().st_mode & 0o111


def test_card_readiness_script_is_installed_and_the_installed_hook_imports_it(tmp_path):
    target = tmp_path / "proj"
    target.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "agent/CAT-002", str(target)], check=True)
    install(target)
    readiness = target / "scripts" / "card_readiness.py"
    assert readiness.read_text() == (REPO_ROOT / "scripts" / "card_readiness.py").read_text()
    # a project venv whose python is the one running these tests (it has yaml)
    python = target / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(0o755)
    (target / "cards" / "CAT-002-x.md").write_text(
        "---\nid: CAT-002\nstatus: todo\nrelease: R1\n---\n\n## Open questions\n- Which provider?\n")
    payload = json.dumps({"prompt": "/orchestrate CAT-002", "cwd": str(target)})
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(target)}
    result = subprocess.run([str(target / ".claude" / "hooks" / "card-branch-guard.sh")], input=payload,
                            capture_output=True, text=True, cwd=target, env=env)
    # the import worked: the readiness check ran and blocked on the open question, no systemMessage
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert "    - Which provider?" in result.stderr and result.stdout == ""


def test_existing_settings_gain_card_branch_guard_once_and_keep_own_prompt_hooks(tmp_path):
    (tmp_path / ".claude").mkdir()
    own = {"hooks": [{"type": "command", "command": "./prompt-lint.sh"}]}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [own]}}))
    install(tmp_path)
    install(tmp_path)
    assert user_prompt_submit(tmp_path) == ["./prompt-lint.sh", CARD_BRANCH_COMMAND]
    assert [c for _, c in pre_tool_use(tmp_path)].count(DELEGATION_COMMAND) == 1


# ---------- retired denies: git-guard.sh guards these commands now ----------

def deny_list(target: Path) -> list[str]:
    return json.loads((target / ".claude" / "settings.json").read_text())["permissions"]["deny"]


def test_template_no_longer_denies_git_push_literally():
    template = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text())
    assert "Bash(git push *)" not in template["permissions"]["deny"]
    assert "Bash(git checkout *)" in template["permissions"]["deny"]


def test_reinstall_removes_the_old_git_push_deny_and_keeps_the_rest(tmp_path):
    (tmp_path / ".claude").mkdir()
    old = {"permissions": {"deny": ["Bash(git push *)", "Bash(git checkout *)", "Bash(rm -rf *)"]}}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps(old))
    result = install(tmp_path)
    install(tmp_path)
    deny = deny_list(tmp_path)
    assert "Bash(git push *)" not in deny
    assert deny.count("Bash(git checkout *)") == 1
    assert "Bash(rm -rf *)" in deny
    assert "removed retired template denies" in result.stdout


def test_fresh_install_has_no_git_push_deny(tmp_path):
    install(tmp_path)
    assert "Bash(git push *)" not in deny_list(tmp_path)


def test_reinstall_removes_the_old_gh_pr_create_deny_and_adds_ready(tmp_path):
    (tmp_path / ".claude").mkdir()
    old = {"permissions": {"deny": ["Bash(gh pr create *)", "Bash(gh pr merge *)"]}}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps(old))
    install(tmp_path)
    install(tmp_path)
    deny = deny_list(tmp_path)
    assert "Bash(gh pr create *)" not in deny
    assert deny.count("Bash(gh pr merge *)") == 1
    assert deny.count("Bash(gh pr ready *)") == 1


# ---------- git pre-push hook ----------

PRE_PUSH = REPO_ROOT / "scripts" / "git-hooks" / "pre-push"


def git_repo(path: Path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    return path


def test_install_into_a_git_repo_installs_the_pre_push_hook(tmp_path):
    repo = git_repo(tmp_path / "p")
    result = install(repo)
    hook = repo / ".git" / "hooks" / "pre-push"
    assert hook.read_text() == PRE_PUSH.read_text()
    assert hook.stat().st_mode & 0o111
    assert (repo / "scripts" / "git-hooks" / "pre-push").read_text() == PRE_PUSH.read_text()
    assert "installed git pre-push hook" in result.stdout


def test_reinstall_updates_an_earlier_copy_of_the_template_hook(tmp_path):
    repo = git_repo(tmp_path / "p")
    hook = repo / ".git" / "hooks" / "pre-push"
    hook.write_text("#!/usr/bin/env bash\n# claude-agents-template pre-push hook (old)\nexit 0\n")
    result = install(repo)
    assert hook.read_text() == PRE_PUSH.read_text()
    assert "updated git pre-push hook" in result.stdout


def test_existing_project_pre_push_hook_is_never_overwritten(tmp_path):
    repo = git_repo(tmp_path / "p")
    hook = repo / ".git" / "hooks" / "pre-push"
    own = "#!/bin/sh\n./run-my-checks.sh\n"
    hook.write_text(own)
    for _ in range(2):
        result = install(repo)
        assert hook.read_text() == own
        assert "already exists and is not this template's" in result.stderr
        assert "NOT installed" in result.stderr


def test_core_hooks_path_skips_the_hook_with_a_warning(tmp_path):
    repo = git_repo(tmp_path / "p")
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", ".husky"], check=True)
    result = install(repo)
    assert not (repo / ".git" / "hooks" / "pre-push").exists()
    assert not (repo / ".husky" / "pre-push").exists()
    assert "core.hooksPath is set to '.husky'" in result.stderr


def test_target_that_is_not_a_git_repo_gets_a_warning_and_no_hook(tmp_path):
    result = install(tmp_path)
    assert "is not the root of a git repository: git pre-push hook not installed" in result.stderr
    assert not (tmp_path / ".git").exists()
    assert (tmp_path / "scripts" / "git-hooks" / "pre-push").stat().st_mode & 0o111


def test_subdirectory_of_a_repo_is_not_treated_as_the_repo(tmp_path):
    repo = git_repo(tmp_path / "p")
    sub = repo / "service"
    sub.mkdir()
    result = install(sub)
    assert not (repo / ".git" / "hooks" / "pre-push").exists()
    assert "is not the root of a git repository" in result.stderr


def test_install_into_a_temp_dir_end_to_end(tmp_path):
    """Acceptance: pre-push installed, old denies removed, an existing pre-push kept."""
    fresh = git_repo(tmp_path / "fresh")
    (fresh / ".claude").mkdir()
    (fresh / ".claude" / "settings.json").write_text(json.dumps(
        {"permissions": {"deny": ["Bash(git push *)", "Bash(gh pr create *)", "Bash(git merge *)"]}}))
    install(fresh)
    assert (fresh / ".git" / "hooks" / "pre-push").read_text() == PRE_PUSH.read_text()
    deny = deny_list(fresh)
    assert "Bash(git push *)" not in deny and "Bash(gh pr create *)" not in deny
    assert "Bash(git merge *)" in deny
    kept = git_repo(tmp_path / "kept")
    (kept / ".git" / "hooks" / "pre-push").write_text("#!/bin/sh\nexit 0\n")
    install(kept)
    assert (kept / ".git" / "hooks" / "pre-push").read_text() == "#!/bin/sh\nexit 0\n"


def test_review_inbox_script_is_installed_executable_and_runs(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "review-inbox.py"
    assert script.read_text() == (REPO_ROOT / "scripts" / "review-inbox.py").read_text()
    assert script.stat().st_mode & 0o111
    result = subprocess.run([sys.executable, str(script), "status"], capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "open=0" in result.stdout


def test_review_inbox_is_created_when_absent_and_never_overwritten(tmp_path):
    first = install(tmp_path)
    inbox = tmp_path / "REVIEW_INBOX.md"
    assert inbox.read_text() == (REPO_ROOT / "REVIEW_INBOX.md.template").read_text()
    assert "created REVIEW_INBOX.md from template" in first.stdout
    assert not (tmp_path / "REVIEW_INBOX.md.template").exists()
    inbox.write_text("# mine\n\n## Open\n\n- RI-001 | x\n")
    again = install(tmp_path)
    assert inbox.read_text() == "# mine\n\n## Open\n\n- RI-001 | x\n"
    assert "REVIEW_INBOX.md already exists" in again.stdout


def test_reinstall_overwrites_the_review_inbox_script_but_not_the_inbox(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "review-inbox.py"
    script.write_text("# stale copy\n")
    install(tmp_path)
    assert script.read_text() == (REPO_ROOT / "scripts" / "review-inbox.py").read_text()


def test_pipeline_baseline_and_example_workflows_are_copied_and_always_overwritten(tmp_path):
    install(tmp_path)
    baseline = tmp_path / "docs" / "pipeline-baseline.md"
    assert baseline.read_text() == (REPO_ROOT / "docs" / "pipeline-baseline.md").read_text()
    baseline.write_text("stale")
    install(tmp_path)
    assert baseline.read_text() == (REPO_ROOT / "docs" / "pipeline-baseline.md").read_text()
    src = REPO_ROOT / "docs" / "examples" / "workflows"
    copied = tmp_path / "docs" / "examples" / "workflows"
    names = sorted(p.name for p in src.iterdir())
    assert names and sorted(p.name for p in copied.iterdir()) == names
    stale = copied / names[0]
    stale.write_text("stale")
    install(tmp_path)
    assert stale.read_text() == (src / names[0]).read_text()
    assert [p.name for p in (tmp_path / "docs" / "examples").iterdir()] == ["workflows"]  # not eslint/
    assert not (tmp_path / "cards").exists() or not list((tmp_path / "cards").glob("INFRA-*"))  # no r0 cards


# ---------- suggested R0 cards (--with-r0 / --without-r0) ----------

R0_SRC = REPO_ROOT / "examples" / "cards" / "r0"
R0_NAMES = sorted(p.name for p in R0_SRC.glob("*.md"))


def cards_in(target: Path) -> list[str]:
    return sorted(p.name for p in (target / "cards").glob("*.md"))


def install_on_terminal(target: Path, answer: str) -> subprocess.CompletedProcess:
    """Run install.sh with a pseudo-terminal as stdin, the way a person runs it, typing `answer`."""
    import pty
    master, slave = pty.openpty()
    try:
        os.write(master, answer.encode())
        result = subprocess.run(["bash", str(SCRIPT), str(target)], capture_output=True, text=True,
                                stdin=slave, timeout=60)
    finally:
        os.close(master)
        os.close(slave)
    assert result.returncode == 0, result.stderr
    return result


def test_check_pipeline_script_is_installed_executable_and_runs(tmp_path):
    result = install(tmp_path)
    script = tmp_path / "scripts" / "check-pipeline.py"
    assert script.read_text() == (REPO_ROOT / "scripts" / "check-pipeline.py").read_text()
    assert script.stat().st_mode & 0o111 and "scripts/check-pipeline.py" in result.stdout
    assert (tmp_path / ".claude" / "skills" / "assess-pipeline" / "SKILL.md").is_file()
    run = subprocess.run([sys.executable, str(script), "--json", str(tmp_path)], capture_output=True, text=True)
    assert run.returncode == 0 and json.loads(run.stdout)["workflows"] == []


def test_with_r0_copies_the_cards_into_an_empty_cards_dir_and_they_lint(tmp_path):
    result = install(tmp_path, "--with-r0")
    assert cards_in(tmp_path) == R0_NAMES and len(R0_NAMES) >= 10
    assert (tmp_path / "cards" / ".gitkeep").exists()
    assert "copied the suggested R0 cards" in result.stdout
    lint = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "lint-cards.py"), str(tmp_path / "cards")],
                          capture_output=True, text=True)
    assert lint.returncode == 0, lint.stdout


def test_with_r0_is_refused_when_cards_already_exist_and_the_card_is_kept(tmp_path):
    (tmp_path / "cards").mkdir()
    mine = tmp_path / "cards" / "CAT-001-mine.md"
    mine.write_text("my card\n")
    result = install(tmp_path, "--with-r0")
    assert cards_in(tmp_path) == ["CAT-001-mine.md"] and mine.read_text() == "my card\n"
    assert "--with-r0 skipped: cards/ already holds cards" in result.stdout


def test_with_r0_twice_does_not_overwrite_cards_the_human_edited(tmp_path):
    install(tmp_path, "--with-r0")
    edited = tmp_path / "cards" / R0_NAMES[0]
    edited.write_text("edited by the human\n")
    result = install(tmp_path, "--with-r0")
    assert edited.read_text() == "edited by the human\n"
    assert "skipped" in result.stdout


def test_without_r0_never_copies_never_asks_and_is_silent_about_it(tmp_path):
    result = install(tmp_path, "--without-r0")
    assert cards_in(tmp_path) == [] and "R0" not in result.stdout


def test_both_flags_together_are_a_usage_error_and_install_nothing(tmp_path):
    result = subprocess.run(["bash", str(SCRIPT), "--with-r0", "--without-r0", str(tmp_path)], capture_output=True,
                            text=True, stdin=subprocess.DEVNULL)
    assert result.returncode == 2 and "cannot be used together" in result.stderr and "Usage:" in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_unknown_option_and_two_targets_are_usage_errors(tmp_path):
    for args in (["--bogus", str(tmp_path)], [str(tmp_path), str(tmp_path)]):
        result = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        assert result.returncode == 2 and "Usage:" in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_no_flag_without_a_terminal_copies_nothing_prints_the_hint_and_does_not_hang(tmp_path):
    result = install(tmp_path)  # stdin is /dev/null; install() has a timeout, so a prompt would fail the test
    assert cards_in(tmp_path) == []
    hints = [l for l in result.stdout.splitlines() if "--with-r0" in l]
    assert len(hints) == 1 and "no terminal" in hints[0]


def test_no_flag_with_a_pipe_as_stdin_behaves_like_no_terminal(tmp_path):
    result = subprocess.run(["bash", str(SCRIPT), str(tmp_path)], input="y\n", capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and cards_in(tmp_path) == [] and "no terminal" in result.stdout


def test_no_flag_with_existing_cards_says_nothing_about_r0(tmp_path):
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards" / "CAT-001-mine.md").write_text("x\n")
    result = install(tmp_path)
    assert "R0" not in result.stdout and cards_in(tmp_path) == ["CAT-001-mine.md"]
    result = install_on_terminal(tmp_path, "y\n")  # even on a terminal: cards exist, so no question
    assert "Add the suggested R0 cards" not in result.stdout and cards_in(tmp_path) == ["CAT-001-mine.md"]


def test_no_flag_on_a_terminal_answered_y_copies_the_cards(tmp_path):
    result = install_on_terminal(tmp_path, "y\n")
    assert "Add the suggested R0 cards to cards/? [y/N]" in result.stdout
    assert cards_in(tmp_path) == R0_NAMES


@pytest.mark.parametrize("answer", ["n\n", "\n", "maybe\n"])
def test_no_flag_on_a_terminal_answered_n_or_nothing_copies_nothing(tmp_path, answer):
    result = install_on_terminal(tmp_path, answer)
    assert "Add the suggested R0 cards to cards/? [y/N]" in result.stdout
    assert cards_in(tmp_path) == [] and "R0 cards not added" in result.stdout


def test_specs_template_is_copied_and_always_overwritten_and_project_specs_are_kept(tmp_path):
    install(tmp_path)
    template = tmp_path / "docs" / "specs" / "TEMPLATE.md"
    assert template.read_text() == (REPO_ROOT / "docs" / "specs" / "TEMPLATE.md").read_text()
    template.write_text("edited")
    (tmp_path / "docs" / "specs" / "catalog-browsing.md").write_text("# project spec\n")
    install(tmp_path)
    assert template.read_text() == (REPO_ROOT / "docs" / "specs" / "TEMPLATE.md").read_text()
    assert (tmp_path / "docs" / "specs" / "catalog-browsing.md").read_text() == "# project spec\n"


def test_example_specs_are_not_installed_and_docs_specs_is_created_when_absent(tmp_path):
    install(tmp_path)
    assert sorted(p.name for p in (tmp_path / "docs" / "specs").iterdir()) == ["TEMPLATE.md"]


def test_tdd_check_script_is_installed_executable_and_runs(tmp_path):
    install(tmp_path)
    script = tmp_path / "scripts" / "tdd-check.py"
    assert script.read_text() == (REPO_ROOT / "scripts" / "tdd-check.py").read_text()
    assert script.stat().st_mode & 0o111
    result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert result.returncode == 0 and "--test-cmd" in result.stdout
