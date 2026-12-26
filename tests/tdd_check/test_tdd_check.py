"""scripts/tdd-check.py on a fixture git repository: the red checkpoint, the order, the lock, exempt cards."""
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "tdd-check.py"
UNIT = "PYTHONPATH=. python3 tests/test_add.py"
E2E = "PYTHONPATH=. python3 e2e/test_flow.py"
RED_MSG = "test(CAT-002): failing tests for AC-1..AC-2"
FAILING_TEST = "from app import add\nassert add(1, 2) == 3  # AC-1\n"
APP = "def add(a, b):\n    return a + b\n"
TRAILER = "Test-change: tests/test_add.py — asserted the wrong sum — approved by product-qa-reviewer"


def card(card_id="CAT-002", type_="feature", critical=False):
    return (f"---\nid: {card_id}\ntitle: A card title\ntype: {type_}\ncritical: {str(critical).lower()}\n"
            "status: in_progress\n---\n\n## Context\nx\n")


class Repo:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("README.md", "x\n")
        self.write("cards/CAT-002-browse.md", card())
        self.write("cards/INFRA-001-ci.md", card("INFRA-001", "infra"))
        self.commit("init")
        self.git("switch", "-q", "-c", "agent/CAT-002")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.path), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                              check=True, capture_output=True, text=True).stdout

    def write(self, name, text):
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit(self, message, files=None):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def red(self, test=FAILING_TEST, extra=None):
        self.write("tests/test_add.py", test)
        for name, text in (extra or {}).items():
            self.write(name, text)
        self.commit(RED_MSG)

    def impl(self):
        self.write("app.py", APP)
        self.commit("feat(CAT-002): add numbers")

    def check(self, *args, card_id="CAT-002", cmds=(UNIT,)):
        argv = [sys.executable, str(SCRIPT), "--card", card_id, "--repo", str(self.path),
                "--cards-dir", str(self.path / "cards"), "--context", str(self.path / "CONTEXT.md")]
        for cmd in cmds:
            argv += ["--test-cmd", cmd]
        return subprocess.run(argv + list(args), capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    outside = tmp_path / "tmp"
    outside.mkdir()
    monkeypatch.setenv("TMPDIR", str(outside))
    return Repo(tmp_path / "repo")


def problems(result):
    return result.stdout.strip().splitlines()


def test_red_then_implementation_is_red_proven(repo):
    repo.red()
    repo.impl()
    result = repo.check()
    assert result.returncode == 0, result.stdout
    assert problems(result)[0].startswith("tdd: red-proven (red ")


def test_red_before_any_implementation_commit_is_fine(repo):
    repo.red()
    result = repo.check(cmds=("PYTHONPATH=. python3 -c 'import app'",))
    # HEAD has no app yet: the HEAD run fails, so the card is not proven; the order itself is not a problem
    assert result.returncode == 1
    assert all("implementation before red" not in line for line in problems(result))


def test_red_commit_that_passes_fails(repo):
    repo.red(test="assert 1 + 1 == 2  # AC-1\n")
    repo.impl()
    result = repo.check()
    assert result.returncode == 1
    assert any("every test command passed; at least one must fail" in line for line in problems(result))


def test_implementation_before_red_fails(repo):
    repo.impl()
    repo.red()
    result = repo.check()
    assert result.returncode == 1
    assert any("implementation before red" in line for line in problems(result))


def test_no_red_checkpoint_fails(repo):
    repo.impl()
    result = repo.check()
    assert result.returncode == 1
    assert "no red checkpoint" in result.stdout


def test_red_commit_with_production_code_fails(repo):
    repo.red(extra={"src/helper.py": "x = 1\n"})
    repo.impl()
    result = repo.check()
    assert result.returncode == 1
    assert any("non-test files: src/helper.py" in line for line in problems(result))


def test_extra_test_path_is_accepted(repo):
    repo.red(extra={"features/add.feature": "Scenario: add\n"})
    repo.impl()
    assert repo.check().returncode == 1
    assert repo.check("--test-path", "features").returncode == 0


def test_locked_test_changed_without_trailer_fails(repo):
    repo.red()
    repo.impl()
    repo.write("tests/test_add.py", "from app import add\nassert add(1, 2) == 3  # AC-1, bent\n")
    repo.commit("fix(CAT-002): tweak")
    result = repo.check()
    assert result.returncode == 1
    assert any("without a `Test-change:` trailer: tests/test_add.py" in line for line in problems(result))


def test_locked_test_changed_with_trailer_is_ok(repo):
    repo.red()
    repo.impl()
    repo.write("tests/test_add.py", "from app import add\nassert add(2, 2) == 4  # AC-1, fixed\n")
    repo.commit(f"fix(CAT-002): correct the test\n\n{TRAILER}")
    result = repo.check()
    assert result.returncode == 0, result.stdout


def test_trailer_for_another_file_does_not_cover_the_change(repo):
    repo.red()
    repo.impl()
    repo.write("tests/test_add.py", "from app import add\nassert add(2, 2) == 4\n")
    repo.commit("fix(CAT-002): correct the test\n\nTest-change: tests/other.py — x — approved by product-qa-reviewer")
    assert repo.check().returncode == 1


def test_uncommitted_change_to_a_locked_test_fails(repo):
    repo.red()
    repo.impl()
    repo.write("tests/test_add.py", "from app import add\nassert add(2, 2) == 4\n")
    assert repo.check().returncode == 1


def test_head_must_pass(repo):
    repo.red()
    repo.write("app.py", "def add(a, b):\n    return 0\n")
    repo.commit("feat(CAT-002): wrong")
    result = repo.check()
    assert result.returncode == 1
    assert any(line.startswith("tdd-check: CAT-002: HEAD: test command failed") for line in problems(result))


def test_infra_card_is_exempt(repo):
    result = repo.check(card_id="INFRA-001")
    assert result.returncode == 0
    assert result.stdout.startswith("tdd: exempt (type: infra")


def test_critical_non_feature_card_is_in_scope(repo):
    repo.write("cards/CHK-009-money.md", card("CHK-009", "chore", critical=True))
    repo.commit("chore: card")
    assert repo.check(card_id="CHK-009").returncode == 1  # no red checkpoint for it


def test_two_test_commands_one_red_failure_is_enough(repo):
    repo.write("e2e/test_flow.py", "assert True\n")
    repo.red(extra={"e2e/test_flow.py": "assert 1 == 1  # AC-2\n"})
    repo.impl()
    result = repo.check(cmds=(UNIT, E2E))
    assert result.returncode == 0, result.stdout


def test_two_test_commands_all_must_pass_at_head(repo):
    repo.red(extra={"e2e/test_flow.py": "assert 1 == 2  # AC-2\n"})
    repo.impl()
    result = repo.check(cmds=(UNIT, E2E))
    assert result.returncode == 1
    assert any(f"test command failed: {E2E}" in line for line in problems(result))
    assert all(f"test command failed: {UNIT}" not in line for line in problems(result))


def test_default_commands_come_from_context_md(repo):
    repo.write("CONTEXT.md", "# Ctx\n\n## 5. Development and Validation Scripts\n"
               f"- **Run the application:** `python3 main.py`\n- **Run Tests:** `{UNIT}`\n"
               f"- **Run E2E Tests:** `{E2E}`\n\n## 6. Quality Gates\n- **Run Tests:** `false`\n")
    repo.red(extra={"e2e/test_flow.py": "assert 1 == 2  # AC-2\n"})
    repo.impl()
    result = repo.check(cmds=())
    assert result.returncode == 1  # the e2e command (read from CONTEXT.md) fails at HEAD, `false` of §6 is ignored
    assert [line for line in problems(result) if "test command failed" in line] == [
        f"tdd-check: CAT-002: HEAD: test command failed: {E2E}"]


def test_no_test_command_is_a_problem(repo):
    repo.red()
    repo.impl()
    result = repo.check(cmds=())
    assert result.returncode == 1
    assert "no test command" in result.stdout


def test_install_command_runs_in_the_checkout(repo):
    repo.red()
    repo.impl()
    result = repo.check("--install-cmd", "false")
    assert result.returncode == 1
    assert "install command failed" in result.stdout


def test_missing_card_is_a_problem(repo):
    result = repo.check(card_id="CAT-999")
    assert result.returncode == 1
    assert "not found" in result.stdout
