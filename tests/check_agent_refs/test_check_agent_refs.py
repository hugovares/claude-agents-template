import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_REL = Path("scripts") / "check-agent-refs.sh"
AGENT_REL = Path(".claude") / "agents" / "backend-architect.md"


@pytest.fixture
def repo_copy(tmp_path: Path) -> Path:
    """Minimal copy of what check-agent-refs.sh reads, so edits never touch the real repo."""
    dest = tmp_path / "repo"
    (dest / "scripts").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / SCRIPT_REL, dest / SCRIPT_REL)
    shutil.copytree(REPO_ROOT / ".claude" / "agents", dest / ".claude" / "agents")
    shutil.copytree(REPO_ROOT / ".claude" / "skills", dest / ".claude" / "skills")
    for doc in ("README.md", "CLAUDE.md", "SCENARIOS.md"):
        shutil.copy2(REPO_ROOT / doc, dest / doc)
    return dest


def run_check(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(repo / SCRIPT_REL)], capture_output=True, text=True)


def set_model(repo: Path, line: str | None) -> None:
    agent = repo / AGENT_REL
    text = agent.read_text()
    assert re.search(r"^model:", text, flags=re.M)
    agent.write_text(re.sub(r"^model:.*\n", "" if line is None else f"{line}\n", text, count=1, flags=re.M))


def add_exception(repo: Path, entry: str) -> None:
    script = repo / SCRIPT_REL
    text = script.read_text()
    new_text = text.replace('PINNED_MODEL_EXCEPTIONS=""', f'PINNED_MODEL_EXCEPTIONS="{entry}"', 1)
    assert new_text != text
    script.write_text(new_text)


def set_tools(repo: Path, line: str | None) -> None:
    agent = repo / AGENT_REL
    text = agent.read_text()
    assert re.search(r"^tools:", text, flags=re.M)
    agent.write_text(re.sub(r"^tools:.*\n", "" if line is None else f"{line}\n", text, count=1, flags=re.M))


def test_real_repo_passes():
    result = run_check(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "== 2. No agent can delegate (no Agent tool) ==\nOK" in result.stdout
    assert "== 5. Agent model is a tier alias ==\nOK" in result.stdout


@pytest.mark.parametrize("tools", ["tools: Read, Agent, Grep", "tools: Agent(frontend-engineer), Read",
                                   "tools: Read, Task"])
def test_agent_with_delegation_tool_fails(repo_copy, tools):
    set_tools(repo_copy, tools)
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert f"DELEGATES: {AGENT_REL.as_posix()}" in result.stdout


def test_agent_without_tools_fails(repo_copy):
    set_tools(repo_copy, None)
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert f"MISSING: {AGENT_REL.as_posix()} has no `tools:`" in result.stdout


def test_tool_names_containing_agent_are_not_flagged(repo_copy):
    set_tools(repo_copy, "tools: Read, AgentNotes, Grep")
    assert run_check(repo_copy).returncode == 0


def test_stale_agent_name_in_skill_reference_file_is_caught(repo_copy):
    ref = repo_copy / ".claude" / "skills" / "orchestrate" / "reference" / "triage.md"
    ref.write_text(ref.read_text() + "\nAsk `removed-specialist` first.\n")
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert "REVIEW: `removed-specialist`" in result.stdout


@pytest.mark.parametrize("alias", ["sonnet", "opus", "haiku", "fable", "inherit"])
def test_every_alias_is_accepted(repo_copy, alias):
    set_model(repo_copy, f"model: {alias}")
    assert run_check(repo_copy).returncode == 0


def test_full_model_id_fails_naming_the_file(repo_copy):
    set_model(repo_copy, "model: claude-sonnet-5")
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert f"PINNED: {AGENT_REL.as_posix()} has `model: claude-sonnet-5`" in result.stdout
    assert "retired" in result.stdout


def test_missing_model_fails_naming_the_file(repo_copy):
    set_model(repo_copy, None)
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert f"MISSING: {AGENT_REL.as_posix()} has no `model:`" in result.stdout


def test_explicit_exception_allows_a_pinned_id(repo_copy):
    set_model(repo_copy, "model: claude-sonnet-5")
    add_exception(repo_copy, "backend-architect:claude-sonnet-5")
    assert run_check(repo_copy).returncode == 0


def test_exception_for_another_agent_does_not_cover_this_one(repo_copy):
    set_model(repo_copy, "model: claude-sonnet-5")
    add_exception(repo_copy, "frontend-engineer:claude-sonnet-5")
    assert run_check(repo_copy).returncode == 1


def test_model_outside_frontmatter_is_ignored(repo_copy):
    set_model(repo_copy, None)
    agent = repo_copy / AGENT_REL
    agent.write_text(agent.read_text() + "\nmodel: sonnet\n")
    assert run_check(repo_copy).returncode == 1


REVIEWER_REL = Path(".claude") / "agents" / "code-reviewer.md"
REVIEW_HEADING = "== 6. code-reviewer is independent and wired in =="


def edit_reviewer(repo: Path, pattern: str, replacement: str) -> None:
    path = repo / REVIEWER_REL
    text = path.read_text()
    new_text = re.sub(pattern, replacement, text, count=1, flags=re.M)
    assert new_text != text
    path.write_text(new_text)


def test_real_code_reviewer_is_opus_read_only_and_referenced():
    text = (REPO_ROOT / REVIEWER_REL).read_text()
    frontmatter = text.split("---")[1]
    assert re.search(r"^model: opus$", frontmatter, flags=re.M)
    assert re.search(r"^tools: Read, Grep, Glob, Bash$", frontmatter, flags=re.M)
    assert re.search(r"^maxTurns: \d+$", frontmatter, flags=re.M)
    assert f"{REVIEW_HEADING}\nOK" in run_check(REPO_ROOT).stdout


@pytest.mark.parametrize("pattern,replacement", [
    (r"^model:.*$", "model: sonnet"),
    (r"^tools:.*$", "tools: Read, Grep, Glob, Bash, Write"),
    (r"^tools:.*$", "tools: Read, Grep, Glob, Bash, Edit"),
])
def test_code_reviewer_with_wrong_model_or_a_write_tool_fails(repo_copy, pattern, replacement):
    edit_reviewer(repo_copy, pattern, replacement)
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert "MODEL:" in result.stdout or "NOT READ-ONLY:" in result.stdout


def test_missing_code_reviewer_fails(repo_copy):
    (repo_copy / REVIEWER_REL).unlink()
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert "MISSING: .claude/agents/code-reviewer.md" in result.stdout


def test_skill_that_stops_naming_the_code_reviewer_fails(repo_copy):
    skill = repo_copy / ".claude" / "skills" / "orchestrate" / "SKILL.md"
    skill.write_text(skill.read_text().replace("code-reviewer", "reviewer-agent"))
    result = run_check(repo_copy)
    assert result.returncode == 1
    assert "UNREFERENCED: .claude/skills/orchestrate/SKILL.md" in result.stdout
