import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "install.sh"
REQ_WARNING = "requirements-dev.txt already exists"


def install(target: Path) -> subprocess.CompletedProcess:
    result = subprocess.run(["bash", str(SCRIPT), str(target)], capture_output=True, text=True)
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


def test_session_log_template_is_copied_once_and_never_overwritten(tmp_path):
    result = install(tmp_path)
    template = tmp_path / "SESSION_LOG.md.template"
    assert template.read_text() == (REPO_ROOT / "SESSION_LOG.md.template").read_text()
    assert "copied SESSION_LOG.md.template" in result.stdout
    template.write_text("project-owned\n")
    result = install(tmp_path)
    assert template.read_text() == "project-owned\n"
    assert "SESSION_LOG.md.template already exists" in result.stdout
