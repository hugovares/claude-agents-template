"""delegation-guard.sh, called as Claude Code calls it: JSON on stdin, exit 2 blocks."""
import json
import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPO_ROOT / ".claude" / "hooks" / "delegation-guard.sh"

CARD = "---\nid: CAT-002\nstatus: todo\n---\n\n## Story\nAs a shopper...\n"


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


def run(repo: Path, tool: str, tool_input: dict, agent_id: str | None = None) -> subprocess.CompletedProcess:
    payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input,
               "cwd": str(repo)}
    if agent_id:
        payload.update(agent_id=agent_id, agent_type="frontend-engineer")
    return run_raw(json.dumps(payload), repo)


def write(repo: Path, rel: str, content: str = "x", agent_id: str | None = None):
    return run(repo, "Write", {"file_path": str(repo / rel), "content": content}, agent_id)


def edit(repo: Path, rel: str, old: str, new: str, replace_all: bool = False):
    return run(repo, "Edit", {"file_path": str(repo / rel), "old_string": old, "new_string": new,
                              "replace_all": replace_all})


def assert_allowed(result):
    assert (result.returncode, result.stderr) == (0, "")


def assert_blocked(result, *fragments):
    assert result.returncode == 2, result.stderr
    assert result.stderr.startswith("delegation-guard: ")
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr


@pytest.fixture
def agent_repo(tmp_path):
    return make_repo(tmp_path / "agent", "agent/CAT-002")


@pytest.fixture
def card(agent_repo):
    path = agent_repo / "cards" / "CAT-002-browse.md"
    path.parent.mkdir()
    path.write_text(CARD)
    return "cards/CAT-002-browse.md"


# ---------- the acceptance cases ----------

def test_main_session_on_agent_branch_is_blocked_on_product_code(agent_repo):
    assert_blocked(write(agent_repo, "src/x.ts"), "src/x.ts", "doesn't implement",
                   "Delegate this task card", "Agent tool")


def test_main_session_on_agent_branch_may_write_plan(agent_repo):
    assert_allowed(write(agent_repo, "PLAN.md", "# Plan"))


def test_subagent_on_agent_branch_may_write_product_code(agent_repo):
    assert_allowed(write(agent_repo, "src/x.ts", agent_id="a754ccb0d76962836"))


def test_main_branch_is_unchanged(tmp_path):
    repo = make_repo(tmp_path / "main", "main")
    assert_allowed(write(repo, "src/x.ts"))


# ---------- allowlist ----------

@pytest.mark.parametrize("rel", ["PLAN.md", "SESSION_LOG.md", "REVIEW_INBOX.md", "CONTEXT.md", "BACKLOG.md"])
def test_root_coordination_files_are_allowed(agent_repo, rel):
    assert_allowed(write(agent_repo, rel))
    assert_allowed(run(agent_repo, "MultiEdit", {"file_path": str(agent_repo / rel), "edits": []}))


@pytest.mark.parametrize("rel", ["docs/PLAN.md", "src/CONTEXT.md", "plan.md", "README.md",
                                 "SESSION_LOG.md.template", "REVIEW_INBOX.md.template", "docs/REVIEW_INBOX.md", ".claude/settings.json", "tests/test_x.py"])
def test_everything_else_in_the_repo_is_blocked(agent_repo, rel):
    assert_blocked(write(agent_repo, rel), rel)


@pytest.mark.parametrize("tool", ["Edit", "MultiEdit"])
def test_edit_tools_are_blocked_on_product_code(agent_repo, tool):
    tool_input = {"file_path": str(agent_repo / "src" / "app.py"), "old_string": "a", "new_string": "b",
                  "edits": [{"old_string": "a", "new_string": "b"}]}
    assert_blocked(run(agent_repo, tool, tool_input), "src/app.py")


def test_notebook_edit_is_blocked(agent_repo):
    assert_blocked(run(agent_repo, "NotebookEdit", {"notebook_path": str(agent_repo / "nb.ipynb"),
                                                    "new_source": "x"}), "nb.ipynb")


def test_relative_path_resolves_against_cwd(agent_repo):
    assert_blocked(run(agent_repo, "Write", {"file_path": "src/x.ts", "content": "x"}), "src/x.ts")
    assert_allowed(run(agent_repo, "Write", {"file_path": "PLAN.md", "content": "x"}))


def test_dot_dot_cannot_disguise_product_code(agent_repo):
    assert_blocked(write(agent_repo, "cards/../src/x.ts"), "src/x.ts")


def test_symlink_to_product_code_is_resolved(agent_repo):
    (agent_repo / "src").mkdir()
    (agent_repo / "src" / "x.ts").write_text("x")
    (agent_repo / "PLAN.md").symlink_to(agent_repo / "src" / "x.ts")
    assert_blocked(write(agent_repo, "PLAN.md"), "src/x.ts")


def test_path_outside_any_repository_is_allowed(agent_repo, tmp_path):
    outside = tmp_path / "scratch" / "notes.md"
    assert_allowed(run(agent_repo, "Write", {"file_path": str(outside), "content": "x"}))


@pytest.mark.parametrize("branch", ["feature/x", "agentx", "agent"])
def test_non_agent_branches_are_unchanged(tmp_path, branch):
    assert_allowed(write(make_repo(tmp_path / "r", branch), "src/x.ts"))


def test_detached_head_is_unchanged(agent_repo):
    (agent_repo / ".git" / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n")
    assert_allowed(write(agent_repo, "src/x.ts"))


def test_agent_type_alone_does_not_count_as_subagent(agent_repo):
    payload = {"tool_name": "Write", "agent_type": "backend-architect", "cwd": str(agent_repo),
               "tool_input": {"file_path": str(agent_repo / "src" / "x.ts"), "content": "x"}}
    assert_blocked(run_raw(json.dumps(payload), agent_repo), "src/x.ts")


# ---------- story cards: frontmatter only ----------

def test_card_frontmatter_edit_is_allowed(agent_repo, card):
    assert_allowed(edit(agent_repo, card, "status: todo", "status: done"))


def test_card_body_edit_is_blocked(agent_repo, card):
    assert_blocked(edit(agent_repo, card, "As a shopper", "As an admin"), card, "body")


def test_card_write_changing_only_frontmatter_is_allowed(agent_repo, card):
    assert_allowed(write(agent_repo, card, CARD.replace("status: todo", "status: in_progress")))


def test_card_write_changing_body_is_blocked(agent_repo, card):
    assert_blocked(write(agent_repo, card, CARD + "\nextra\n"), "body")


def test_card_edit_removing_frontmatter_delimiter_is_blocked(agent_repo, card):
    assert_blocked(edit(agent_repo, card, "status: todo\n---\n", "status: todo\n"), card)


def test_card_multiedit_is_checked_as_a_whole(agent_repo, card):
    edits = [{"old_string": "status: todo", "new_string": "status: done"},
             {"old_string": "shopper", "new_string": "admin"}]
    assert_blocked(run(agent_repo, "MultiEdit", {"file_path": str(agent_repo / card), "edits": edits}),
                   "body")
    assert_allowed(run(agent_repo, "MultiEdit", {"file_path": str(agent_repo / card), "edits": edits[:1]}))


def test_new_card_is_blocked(agent_repo, card):
    assert_blocked(write(agent_repo, "cards/CAT-003-new.md", CARD), "doesn't exist", "human")


def test_card_in_subdirectory_is_not_a_card(agent_repo, card):
    assert_blocked(write(agent_repo, "cards/old/CAT-001.md", CARD), "cards/old/CAT-001.md")


# ---------- fail-closed on agent/*, open elsewhere ----------

def test_invalid_json_on_agent_branch_is_blocked(agent_repo):
    assert_blocked(run_raw("{not json", agent_repo, project_dir=agent_repo),
                   "couldn't interpret the hook input", "fail-closed")


def test_invalid_json_uses_project_dir_when_cwd_is_elsewhere(agent_repo, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert_blocked(run_raw("{not json", elsewhere, project_dir=agent_repo), "fail-closed")


def test_invalid_json_on_main_branch_is_allowed(tmp_path):
    repo = make_repo(tmp_path / "main", "main")
    assert_allowed(run_raw("{not json", repo, project_dir=repo))


@pytest.mark.parametrize("payload", [[], {"tool_name": "Write"},
                                     {"tool_name": "Write", "tool_input": {"content": "x"}}])
def test_uninterpretable_input_on_agent_branch_is_blocked(agent_repo, payload):
    if isinstance(payload, dict):
        payload["cwd"] = str(agent_repo)
    assert_blocked(run_raw(json.dumps(payload), agent_repo, project_dir=agent_repo), "fail-closed")


@pytest.mark.parametrize("old,replace_all", [("not in the card", False), ("o", False), ("", False)])
def test_card_edit_that_cant_be_simulated_is_blocked(agent_repo, card, old, replace_all):
    assert_blocked(edit(agent_repo, card, old, "y", replace_all), "fail-closed", card)


def test_card_edit_with_replace_all_is_simulated(agent_repo, card):
    assert_allowed(edit(agent_repo, card, "todo", "done", replace_all=True))


def test_subagent_is_allowed_even_with_odd_input(agent_repo):
    payload = {"agent_id": "a1", "tool_name": "Write", "tool_input": "not an object"}
    assert_allowed(run_raw(json.dumps(payload), agent_repo, project_dir=agent_repo))
