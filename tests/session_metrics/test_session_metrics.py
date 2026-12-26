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
           "human_interventions", "post_delivery_fixes", "review_rounds", "review_findings",
           "review_fixed", "review_escaped", "tdd", "agents", "session_total"]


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


def template_example() -> str:
    text = TEMPLATE.read_text()
    return text[text.index("```markdown") + len("```markdown"):text.index("```", text.index("```markdown") + 3)]


def test_template_example_parses_with_token_parts(metrics):
    row = metrics.rows(template_example())[0]
    assert row["session_total"].startswith("tokens=9871204 (in=388 cc=412907 cr=9381655 out=76254)")


MODEL_LOG = """## 2026-12-22 10:00 -03:00 — CAT-003
- Metrics:
  - card: CAT-003
  - design: orchestration-skill-v2 (session: claude-sonnet-5+claude-sonnet-5-5)
  - agents:
    - backend-architect: model=claude-sonnet-5-5+claude-haiku-5-5 tokens=13204 (in=4 cc=5100 cr=7000 out=1100) duration=6m12s
    - product-qa-reviewer: model=? tokens=? duration=?
  - session_total: tokens=19474 (in=14 cc=9300 cr=8500 out=1660) duration=31m40s
"""


def test_agents_with_model_and_the_current_format_mix_in_one_log(metrics):
    new, *older = metrics.rows(MODEL_LOG + TOKENS_LOG)
    assert new["design"] == "orchestration-skill-v2 (session: claude-sonnet-5+claude-sonnet-5-5)"
    assert new["agents"] == (
        "backend-architect model=claude-sonnet-5-5+claude-haiku-5-5 tokens=13204 (in=4 cc=5100 cr=7000 out=1100) "
        "duration=6m12s; product-qa-reviewer model=? tokens=? duration=?")
    assert new["session_total"] == "tokens=19474 (in=14 cc=9300 cr=8500 out=1660) duration=31m40s"
    assert [r["agents"].split(";")[0] for r in older] == [
        "backend-architect tokens=1284310 (in=96 cc=88412 cr=1179544 out=16258) duration=6m12s",
        "backend-architect tokens=48210 duration=6m12s"]


def test_template_example_agents_carry_their_model(metrics):
    row = metrics.rows(template_example())[0]
    assert row["design"].startswith("orchestration-skill-v4 (session: ")
    assert all(agent.split(" ")[1].startswith("model=") for agent in row["agents"].split("; "))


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


HUMAN_FIELDS_LOG = """## 2026-12-21 13:00 -03:00 — INFRA-003
- Done: secret scanning workflow
- Human proof: AC-2 — GitHub Actions on throwaway branch proof/INFRA-003 — job failed naming the planted secret
- Human decision: accepted scanning only new commits — full history scan takes 40 min
- Metrics:
  - card: INFRA-003
  - outcome: pending-platform-proof
  - acceptance: 3/4
"""


def test_human_proof_and_decision_fields_leave_the_metrics_intact(metrics):
    row = metrics.rows(HUMAN_FIELDS_LOG)[0]
    assert (row["card"], row["outcome"], row["acceptance"]) == ("INFRA-003", "pending-platform-proof", "3/4")


def test_template_documents_human_proof_and_decision(metrics):
    text = TEMPLATE.read_text()
    assert "- Human proof: " in template_example() and "- Human decision: " in template_example()
    assert "`<criterion> — <where it was proven> — <evidence>`" in text
    assert "`<what was decided> — <why>`" in text
    assert metrics.rows(template_example())[0]["card"] == "CAT-002"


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


REVIEW_LOG = """## 2026-12-24 11:00 -03:00 — CAT-004
- Metrics:
  - card: CAT-004
  - outcome: done
  - acceptance: 4/4
  - post_delivery_fixes: human:
  - review_rounds: 2
  - review_findings: blocker=1 major=2 minor=1 doubt=1
  - review_fixed: 3
  - review_escaped: human:
  - agents:
    - code-reviewer: model=claude-opus-5-5 tokens=310402 (in=22 cc=60120 cr=240118 out=10242) duration=4m20s
  - session_total: tokens=? duration=?

## 2026-12-24 15:00 -03:00 — CAT-005
- Metrics:
  - card: CAT-005
  - outcome: done
  - acceptance: 2/2
  - review_rounds: 0
  - review_findings: skipped
  - review_fixed: 0
  - review_escaped: human:
"""


def test_review_fields_are_parsed_as_written(metrics):
    reviewed, skipped = metrics.rows(REVIEW_LOG)
    assert (reviewed["review_rounds"], reviewed["review_findings"], reviewed["review_fixed"],
            reviewed["review_escaped"]) == ("2", "blocker=1 major=2 minor=1 doubt=1", "3", "human:")
    assert reviewed["agents"].startswith("code-reviewer model=claude-opus-5-5 tokens=310402")
    assert (skipped["review_rounds"], skipped["review_findings"]) == ("0", "skipped")


def test_review_fields_come_out_in_the_table_and_the_csv(tmp_path):
    log = tmp_path / "SESSION_LOG.md"
    log.write_text(REVIEW_LOG + (FIXTURES / "SESSION_LOG.md").read_text().split("<!-- New entries go below this line. -->")[1])
    csv_rows = list(csv.DictReader(io.StringIO(cli(log, "--csv").stdout)))
    assert csv_rows[0]["review_findings"] == "blocker=1 major=2 minor=1 doubt=1"
    assert csv_rows[-1]["review_rounds"] == ""  # an entry from before the gate still parses, with empty cells
    assert [r["review_findings"] for r in table_cells(cli(log).stdout)][:2] == ["blocker=1 major=2 minor=1 doubt=1", "skipped"]


def test_template_documents_and_exemplifies_the_review_fields(metrics):
    text = TEMPLATE.read_text()
    row = metrics.rows(template_example())[0]
    assert row["review_rounds"] == "2" and row["review_fixed"] == "3" and row["review_escaped"] == "human:"
    assert row["review_findings"] == "blocker=1 major=2 minor=1 doubt=1"
    for field in ("review_rounds", "review_findings", "review_fixed", "review_escaped"):
        assert f"`{field}`" in text


def test_tdd_field_is_read_and_older_entries_print_an_empty_cell(metrics):
    text = """## 2026-12-26 10:00 -03:00 — CAT-002
- Metrics:
  - card: CAT-002
  - design: orchestration-skill-v4 (session: claude-sonnet-5-5)
  - outcome: done
  - tdd: red-proven
"""
    assert metrics.rows(text)[0]["tdd"] == "red-proven"
    assert metrics.rows(text.replace("  - tdd: red-proven\n", ""))[0]["tdd"] == ""
