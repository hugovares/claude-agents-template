import csv
import importlib.util
import io
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "session-metrics.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
LOG = FIXTURES / "SESSION_LOG.md"
TEMPLATE = REPO_ROOT / "SESSION_LOG.md.template"
COLUMNS = ["date", "topic", "card", "design", "outcome", "acceptance", "qa_rejections",
           "human_interventions", "post_delivery_fixes", "agents", "session_total"]


@pytest.fixture(scope="module")
def metrics():
    """Import scripts/session-metrics.py (hyphenated name, so not importable directly)."""
    spec = importlib.util.spec_from_file_location("session_metrics", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cli(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, cwd=REPO_ROOT)


def table_cells(stdout: str) -> list[dict[str, str]]:
    """Rows of the fixed-width table, cut at the header's column starts."""
    lines = stdout.splitlines()
    header, rule, body = lines[0], lines[1], lines[2:]
    starts = [i for i in range(len(rule)) if rule[i] == "-" and (i == 0 or rule[i - 1] == " ")]
    assert [header[s:].split()[0] for s in starts] == COLUMNS
    bounds = list(zip(starts, starts[1:] + [None]))
    return [{c: row[a:b].strip() for c, (a, b) in zip(COLUMNS, bounds)} for row in body]


def test_csv_matches_expected_output_exactly():
    result = cli(LOG, "--csv")
    assert result.returncode == 0, result.stderr
    assert result.stdout == (FIXTURES / "expected.csv").read_text()


def test_csv_has_one_row_per_entry_and_one_column_per_field():
    rows = list(csv.DictReader(io.StringIO(cli(LOG, "--csv").stdout)))
    assert [r["date"] for r in rows] == ["2026-11-30 09:15", "2026-12-20 10:00", "2026-12-21 16:30"]
    assert list(rows[0]) == COLUMNS


def test_old_entry_without_metrics_has_empty_fields():
    old = list(csv.DictReader(io.StringIO(cli(LOG, "--csv").stdout)))[0]
    assert old["topic"] == "CAT-001"
    assert all(old[c] == "" for c in COLUMNS[2:])


def test_unmeasured_values_stay_literal():
    pending = list(csv.DictReader(io.StringIO(cli(LOG, "--csv").stdout)))[2]
    assert pending["post_delivery_fixes"] == "human:"
    assert pending["agents"] == "frontend-engineer tokens=41877 duration=5m03s; product-qa-reviewer tokens=? duration=?"
    assert pending["session_total"] == "tokens=? duration=?"


def test_table_has_the_same_cells_as_the_csv():
    result = cli(LOG)
    assert result.returncode == 0, result.stderr
    expected = list(csv.DictReader(io.StringIO((FIXTURES / "expected.csv").read_text())))
    assert table_cells(result.stdout) == expected


def test_template_example_inside_code_fence_is_not_an_entry(metrics):
    assert metrics.rows(TEMPLATE.read_text()) == []


def test_metrics_block_ends_at_next_top_level_bullet(metrics):
    text = "## 2026-01-01 10:00 — X\n- Metrics:\n  - card: X\n- Note: later\n  - outcome: done\n"
    row = metrics.rows(text)[0]
    assert row["card"] == "X" and row["outcome"] == ""


@pytest.mark.parametrize("offset", ["-03:00", "+05:30", "+00:00"])
def test_heading_with_utc_offset_keeps_it_in_the_date(metrics, offset):
    row = metrics.rows(f"## 2026-12-21 14:05 {offset} — CAT-002\n- Metrics:\n  - card: CAT-002\n")[0]
    assert row["date"] == f"2026-12-21 14:05 {offset}"
    assert row["topic"] == "CAT-002" and row["card"] == "CAT-002"


def test_old_and_new_heading_formats_mix_in_one_log(metrics):
    text = "## 2026-11-30 09:15 — CAT-001\n## 2026-12-21 14:05 -03:00 — CAT-002\n"
    assert [(r["date"], r["topic"]) for r in metrics.rows(text)] == [
        ("2026-11-30 09:15", "CAT-001"), ("2026-12-21 14:05 -03:00", "CAT-002")]


def test_malformed_offset_is_not_taken_as_a_date(metrics):
    row = metrics.rows("## 2026-12-21 14:05 -0300 — CAT-002\n")[0]
    assert row["date"] == "" and row["topic"] == "2026-12-21 14:05 -0300 — CAT-002"


def test_template_heading_uses_the_offset_format():
    assert "## YYYY-MM-DD HH:MM -03:00 — <card id or topic>" in TEMPLATE.read_text()


UNREVIEWED_LOG = """## 2026-12-21 10:00 -03:00 — INFRA-001
- Metrics:
  - card: INFRA-001
  - outcome: done-unreviewed
  - acceptance: ?
## 2026-12-21 11:00 -03:00 — INFRA-002
- Metrics:
  - card: INFRA-002
  - outcome: done
  - acceptance: ?
## 2026-12-21 12:00 -03:00 — INFRA-003
- Metrics:
  - card: INFRA-003
  - outcome: done
  - acceptance: 3/3
"""


def test_done_unreviewed_is_kept_as_written(metrics):
    assert metrics.rows(UNREVIEWED_LOG)[0]["outcome"] == "done-unreviewed"


def test_done_without_acceptance_warns_and_output_is_unchanged(tmp_path):
    log = tmp_path / "SESSION_LOG.md"
    log.write_text(UNREVIEWED_LOG)
    result = cli(log, "--csv")
    assert result.returncode == 0
    warnings = result.stderr.splitlines()
    assert warnings == ["warning: entry '2026-12-21 11:00 -03:00' has outcome: done but no acceptance "
                        "(no product-qa-reviewer verdict recorded) — use outcome: done-unreviewed"]
    outcomes = [r["outcome"] for r in csv.DictReader(io.StringIO(result.stdout))]
    assert outcomes == ["done-unreviewed", "done", "done"]


def test_fixture_log_has_no_unreviewed_done_warning():
    assert cli(LOG, "--csv").stderr == ""


def test_template_documents_done_unreviewed():
    assert "`done-unreviewed`" in TEMPLATE.read_text()


TOKENS_LOG = """## 2026-12-21 14:00 -03:00 — CAT-002
- Metrics:
  - card: CAT-002
  - agents:
    - backend-architect: tokens=1284310 (in=96 cc=88412 cr=1179544 out=16258) duration=6m12s
    - product-qa-reviewer: tokens=402715 (in=41 cc=51230 cr=344876 out=6568) duration=3m05s
  - session_total: tokens=9871204 (in=388 cc=412907 cr=9381655 out=76254) duration=31m40s
## 2026-12-20 14:00 -03:00 — CAT-001
- Metrics:
  - card: CAT-001
  - agents:
    - backend-architect: tokens=48210 duration=6m12s
  - session_total: tokens=? duration=31m40s
"""


def test_tokens_with_parts_and_old_format_are_both_kept_whole(metrics):
    new, old = metrics.rows(TOKENS_LOG)
    assert new["session_total"] == "tokens=9871204 (in=388 cc=412907 cr=9381655 out=76254) duration=31m40s"
    assert new["agents"] == ("backend-architect tokens=1284310 (in=96 cc=88412 cr=1179544 out=16258) duration=6m12s; "
                             "product-qa-reviewer tokens=402715 (in=41 cc=51230 cr=344876 out=6568) duration=3m05s")
    assert old["session_total"] == "tokens=? duration=31m40s"
    assert old["agents"] == "backend-architect tokens=48210 duration=6m12s"


def test_template_example_parses_with_token_parts(metrics):
    text = TEMPLATE.read_text()
    example = text[text.index("```markdown") + len("```markdown"):text.index("```", text.index("```markdown") + 3)]
    row = metrics.rows(example)[0]
    assert row["session_total"].startswith("tokens=9871204 (in=388 cc=412907 cr=9381655 out=76254)")


PENDING_LOG = """## 2026-12-21 13:00 -03:00 — INFRA-003
- Metrics:
  - card: INFRA-003
  - outcome: pending-platform-proof
  - acceptance: 3/4
"""


def test_pending_platform_proof_is_kept_and_does_not_warn(metrics, tmp_path):
    assert metrics.rows(PENDING_LOG)[0]["outcome"] == "pending-platform-proof"
    log = tmp_path / "SESSION_LOG.md"
    log.write_text(PENDING_LOG)
    result = cli(log, "--csv")
    assert result.returncode == 0
    assert result.stderr == ""


def test_template_documents_pending_platform_proof():
    text = TEMPLATE.read_text()
    assert "`pending-platform-proof`" in text
    assert "`PENDING-PLATFORM`" in text


def test_heading_without_date_keeps_text_as_topic(metrics):
    assert metrics.rows("## Free topic\n")[0] == {"date": "", "topic": "Free topic",
                                                     **{f: "" for f in COLUMNS[2:]}}


def test_missing_log_exits_1_with_message(tmp_path):
    result = cli(tmp_path / "nope.md")
    assert result.returncode == 1
    assert "no such file" in result.stderr
