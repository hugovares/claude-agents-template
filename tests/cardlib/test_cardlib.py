import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
import cardlib  # noqa: E402


def card_with(questions: str, tmp_path: Path) -> cardlib.Card:
    path = tmp_path / "CAT-001-x.md"
    path.write_text(f"---\nid: CAT-001\nstatus: todo\nrelease: R1\n---\n\n## Notes\n- a note\n\n"
                    f"## Open questions\n{questions}\n\n## Later\n- not a question\n")
    return cardlib.parse_card(path)


@pytest.mark.parametrize("questions,expected", [
    ("", []),
    ("\n\n   \n", []),
    ("- [x] Done", []),
    ("- [X] Done", []),
    ("  - [x] Indented and done", []),
    ("- [ ] Unchecked", ["- [ ] Unchecked"]),
    ("- Buy GitHub Pro?", ["- Buy GitHub Pro?"]),
    ("Plain sentence", ["Plain sentence"]),
    ("<!-- none -->", ["<!-- none -->"]),                       # strict: no comment exception
    ("- [x] Done\n  continuation of it", ["continuation of it"]),  # strict: continuation lines are open
    ("- [x] Done\n- [ ] Open\n\n- plain", ["- [ ] Open", "- plain"]),
    ("```\n- [x] fenced\n```", ["```", "```"]),
    ("-[x] missing space", ["-[x] missing space"]),
])
def test_open_questions(tmp_path, questions, expected):
    assert card_with(questions, tmp_path).open_questions() == expected


def test_not_ready_reasons_counts_plain_bullets(tmp_path):
    card = card_with("- Buy GitHub Pro?\n- [ ] Which?", tmp_path)
    assert cardlib.not_ready_reasons(card, cardlib.index_by_id([card])) == ["2 open questions"]
