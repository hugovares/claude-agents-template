import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "cards-status.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BOARD = FIXTURES / "board"
EXAMPLES = REPO_ROOT / "examples" / "cards"


@pytest.fixture(scope="module")
def status():
    """Import scripts/cards-status.py (hyphenated name, so not importable directly)."""
    spec = importlib.util.spec_from_file_location("cards_status", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, cwd=REPO_ROOT)


def section(stdout: str, title: str) -> list[str]:
    """Lines of one '== title ==' block, stripped, up to the next blank line."""
    lines = stdout.splitlines()
    start = lines.index(f"== {title} ==") + 1
    end = next((i for i in range(start, len(lines)) if not lines[i].strip()), len(lines))
    return [l.strip() for l in lines[start:end]]


def by_id(lines: list[str]) -> dict[str, str]:
    return {l.split()[0]: l.split(None, 1)[1] for l in lines if l != "(none)"}


@pytest.fixture(scope="module")
def board():
    return cli(BOARD)


def test_board_exits_zero(board):
    assert board.returncode == 0, board.stdout


def test_board_groups_by_release_then_status(board):
    assert section(board.stdout, "Board") == [
        "R1",
        "todo",
        "CART-201  Ready card without dependencies",
        "CART-203  Ready card whose dependency is done",
        "done",
        "CART-202  Done card",
        "R2",
        "todo",
        "CART-205  Card waiting on an in-progress dependency",
        "CART-206  Card depending on a missing card",
        "CART-207  Card with an open question",
        "CART-209  Card with a plain-bullet open question",
        "CART-210  Card whose question is checked",
        "in_progress",
        "CART-204  Card in progress",
        "R3",
        "blocked",
        "CART-208  Card blocked by a human decision",
    ]


def test_ready_needs_todo_no_open_questions_and_done_deps(board):
    assert list(by_id(section(board.stdout, "Ready to start"))) == ["CART-201", "CART-203", "CART-210"]


def test_not_ready_names_the_reason_and_the_id(board):
    assert by_id(section(board.stdout, "Not ready")) == {
        "CART-205": "dependency CART-204 is in_progress",
        "CART-206": "dependency CART-299 does not exist",
        "CART-207": "1 open question",
        "CART-209": "1 open question",
        "CART-208": "status is blocked (reason in SESSION_LOG.md)",
    }


def test_in_progress_and_done_cards_are_not_listed_as_candidates(board):
    listed = set(by_id(section(board.stdout, "Ready to start"))) | set(by_id(section(board.stdout, "Not ready")))
    assert not listed & {"CART-202", "CART-204"}


def test_examples(status, tmp_path):
    for sample in EXAMPLES.glob("*.md"):  # the sample cards only: r0/ is a separate set with its own IDs
        shutil.copy(sample, tmp_path / sample.name)
    result = cli(tmp_path)
    assert result.returncode == 0
    assert section(result.stdout, "Ready to start") == ["(none)"]
    assert by_id(section(result.stdout, "Not ready")) == {
        "CAT-002": "dependency CAT-001 does not exist",
        "CHK-003": "dependency CHK-001 does not exist; dependency CHK-002 does not exist; 1 open question",
        "INFRA-001": "2 open questions",
    }


def test_unreadable_cards_are_reported_and_exit_one():
    result = cli(FIXTURES / "unreadable")
    assert result.returncode == 1
    unreadable = [l for l in result.stdout.splitlines() if ": unreadable: " in l]
    assert [Path(l.split(":")[0]).name for l in unreadable] == [
        "CART-302-broken-yaml.md", "CART-303-no-frontmatter.md"]
    assert "frontmatter is not valid YAML" in unreadable[0]
    # The readable card is still shown.
    assert by_id(section(result.stdout, "Ready to start")) == {"CART-301": "Readable card"}


def test_missing_required_field_is_unreadable(tmp_path):
    (tmp_path / "CART-401-x.md").write_text("---\nid: CART-401\nstatus: todo\n---\n", encoding="utf-8")
    result = cli(tmp_path)
    assert result.returncode == 1
    assert "unreadable: missing or non-string field(s): release" in result.stdout


def test_missing_directory_exits_one(tmp_path):
    result = cli(tmp_path / "nope")
    assert result.returncode == 1
    assert "unreadable: not a directory" in result.stdout


def test_empty_directory_exits_zero(tmp_path):
    result = cli(tmp_path)
    assert result.returncode == 0
    assert section(result.stdout, "Board") == ["(no cards)"]


def test_default_directory_is_cards(tmp_path):
    (tmp_path / "cards").mkdir()
    result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode == 0
    assert "(no cards)" in result.stdout


def test_not_ready_reasons_are_combined(status):
    import cardlib
    cards = [cardlib.parse_card(p) for p in sorted(EXAMPLES.glob("*.md"))]
    chk = next(c for c in cards if c.id == "CHK-003")
    assert status.not_ready_reasons(chk, cardlib.index_by_id(cards)) == [
        "dependency CHK-001 does not exist", "dependency CHK-002 does not exist", "1 open question"]


def test_missing_yaml_prints_a_one_line_hint_not_a_traceback():
    code = ('import sys, runpy; sys.modules["yaml"] = None; sys.argv = [sys.argv[1]]; '
            'runpy.run_path(sys.argv[0], run_name="__main__")')
    result = subprocess.run([sys.executable, "-c", code, str(SCRIPT)], capture_output=True, text=True,
                            cwd=REPO_ROOT)
    assert result.returncode == 1
    assert result.stderr.strip() == "cards-status.py: missing module 'yaml': run with .venv/bin/python"
    assert "Traceback" not in result.stderr and result.stdout == ""


def test_board_without_an_inbox_prints_no_review_inbox_section(board):
    assert "Review inbox" not in board.stdout


def test_board_ends_with_the_review_inbox_summary_and_triage_due(tmp_path):
    inbox = tmp_path / "REVIEW_INBOX.md"
    inbox.write_text("# Review Inbox\n\n## Open\n\n"
                     "- RI-001 | 2026-12-25 | ci-review | MAJOR | CAT-1 | #4 | a.ts:1 | repeated: CAT-2 #5 | x\n\n"
                     "## Triaged\n\n## Captured PRs\n")
    result = cli(BOARD, "--inbox", inbox)
    assert result.returncode == 0, result.stderr
    tail = result.stdout.splitlines()[-3:]
    assert tail[0] == "== Review inbox =="
    assert tail[1].strip().startswith("review inbox: open=1")
    assert tail[2].strip().startswith("triage due: repeated: RI-001")


def test_unreadable_inbox_never_changes_the_exit_code(tmp_path):
    inbox = tmp_path / "REVIEW_INBOX.md"
    inbox.write_bytes(b"\xff\xfe bad")
    result = cli(BOARD, "--inbox", inbox)
    assert result.returncode == 0 and "Traceback" not in result.stderr
