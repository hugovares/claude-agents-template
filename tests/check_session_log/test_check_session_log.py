"""scripts/check-session-log.py: --session (latest entry, strict) and the default format check."""
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "check-session-log.py"
TEMPLATE = REPO_ROOT / "SESSION_LOG.md.template"

REVIEW = """  - review_rounds: 1
  - review_findings: blocker=0 major=0 minor=1 doubt=0
  - review_fixed: 0
  - review_escaped: {escaped}
"""


def entry(heading="2026-12-25 21:19 -03:00 — INFRA-018", design="orchestration-skill-v4 (session: claude-sonnet-5-5)",
          outcome="done", proofs=(), decisions=(), fixes="human:", escaped="human:", review=True, drop=(), extra="",
          tdd="red-proven"):
    lines = [f"## {heading}", "- Done: x", "- Blocked: none."]
    lines += [f"- Human proof: {p}" for p in proofs] + [f"- Human decision: {d}" for d in decisions]
    metrics = {
        "card": "INFRA-018", "design": design, "outcome": outcome, "acceptance": "2/3", "qa_rejections": "0",
        "human_interventions": "0", "post_delivery_fixes": fixes,
    }
    if review:
        metrics |= {"review_rounds": "1", "review_findings": "blocker=0 major=0 minor=1 doubt=0",
                    "review_fixed": "0", "review_escaped": escaped}
    if tdd is not None:
        metrics["tdd"] = tdd
    metrics |= {"agents": "", "session_total": "tokens=1 (in=1 cc=0 cr=0 out=0) duration=4m"}
    lines.append("- Metrics:")
    for key, value in metrics.items():
        if key in drop:
            continue
        lines.append(f"  - {key}: {value}".rstrip())
        if key == "agents":
            lines.append("    - code-reviewer: model=claude-opus-5-5 tokens=1 (in=1 cc=0 cr=0 out=0) duration=20s")
    return "\n".join(lines) + extra + "\n"


def check(tmp_path, *entries, session=False, header=""):
    log = tmp_path / "SESSION_LOG.md"
    log.write_text(header + "\n".join(entries))
    args = [sys.executable, str(SCRIPT), *(["--session"] if session else []), str(log)]
    return subprocess.run(args, capture_output=True, text=True)


def ok(result):
    assert (result.returncode, result.stdout) == (0, ""), result.stdout


def fails(result, *fragments):
    assert result.returncode == 1, result.stdout
    for fragment in fragments:
        assert fragment in result.stdout, result.stdout


# ---------- --session ----------

def test_valid_v3_entry_passes_both_modes(tmp_path):
    good = entry(outcome="pending-platform-proof", proofs=["AC-3 — human:"])
    ok(check(tmp_path, good, session=True))
    ok(check(tmp_path, good))


def test_pending_marker_instead_of_human_fails_session(tmp_path):  # "Human proof: AC-1 — pending: ..."
    result = check(tmp_path, entry(outcome="pending-platform-proof", proofs=["AC-1 — pending: run the throwaway PR"]), session=True)
    fails(result, "INFRA-018", "Human proof value", "Human proof: AC-<n> — human:")
    assert "pending-platform-proof needs" in result.stdout  # and so no valid marker is left


def test_pending_platform_proof_without_a_proof_line_fails_session(tmp_path):
    fails(check(tmp_path, entry(outcome="pending-platform-proof"), session=True), "pending-platform-proof needs")


def test_a_proof_line_filled_by_the_session_fails_session(tmp_path):
    fails(check(tmp_path, entry(outcome="pending-platform-proof", proofs=["AC-1 — human:", "AC-2 — run 123 was green"]), session=True),
          "Human proof value")


@pytest.mark.parametrize("fixes,escaped,field", [("0", "human:", "post_delivery_fixes"), ("human:", "0", "review_escaped"),
                                                 ("1 (abc123)", "human:", "post_delivery_fixes")])
def test_human_only_metrics_filled_by_the_session_fail_session(tmp_path, fixes, escaped, field):
    fails(check(tmp_path, entry(fixes=fixes, escaped=escaped), session=True), field, "human:")


def test_missing_metrics_block_fails_session(tmp_path):
    fails(check(tmp_path, "## 2026-12-25 21:19 -03:00 — INFRA-018\n- Done: x\n", session=True), "no `Metrics:` block")


@pytest.mark.parametrize("name", ["acceptance", "review_findings", "session_total", "agents", "design"])
def test_missing_metric_field_fails_session(tmp_path, name):
    fails(check(tmp_path, entry(drop=(name,)), session=True), f"metrics field {name} is missing")


def test_empty_metric_field_fails_session(tmp_path):
    fails(check(tmp_path, entry(outcome=""), session=True), "metrics field outcome is empty")


def test_legacy_design_needs_no_review_fields(tmp_path):
    ok(check(tmp_path, entry(design="orchestration-skill-v2 (session: claude-sonnet-5-5)", review=False), session=True))


def test_review_fields_are_all_or_none(tmp_path):
    ok(check(tmp_path, entry(review=False), session=True))  # never reached the code review: delivery.md leaves them out
    fails(check(tmp_path, entry(drop=("review_rounds",)), session=True), "review_rounds is missing")


def test_experiment_design_is_checked_in_full(tmp_path):
    fails(check(tmp_path, entry(design="my-experiment (session: m)", drop=("acceptance",)), session=True), "acceptance is missing")


def test_only_the_latest_entry_is_judged_by_session(tmp_path):
    old = entry(heading="2026-12-24 10:00 -03:00 — INFRA-017", fixes="0", escaped="0", outcome="pending-platform-proof",
                proofs=["AC-1 — run 1 — green"])
    ok(check(tmp_path, old, entry(), session=True))
    fails(check(tmp_path, entry(), old, session=True), "INFRA-017")


def test_empty_log_fails_session(tmp_path):
    fails(check(tmp_path, "", session=True), "no entry found")


# ---------- default mode ----------

def test_human_filled_values_pass_the_default_mode(tmp_path):
    ok(check(tmp_path, entry(fixes="0", escaped="0 (CI review: 1 MINOR)", outcome="pending-platform-proof",
                             proofs=["AC-3 — PR #46 merged; run 51871629911 shows plan skipped"],
                             decisions=["RI-012 — keep the author check"])))


def test_human_decision_without_dash_is_accepted_but_empty_is_not(tmp_path):
    ok(check(tmp_path, entry(decisions=["Sentry on the free plan, IP storage disabled"])))
    fails(check(tmp_path, entry(decisions=[""])), "Human decision: is empty")


@pytest.mark.parametrize("line", ["AC-1 pending", "AC-1 —", "see the INFRA-009 entry", "AC-x — human:"])
def test_malformed_human_proof_fails_the_default_mode(tmp_path, line):
    fails(check(tmp_path, entry(proofs=[line])), "Human proof: must read")


def test_empty_human_field_fails_the_default_mode(tmp_path):
    fails(check(tmp_path, entry(fixes="")), "post_delivery_fixes is empty")


def test_v3_entry_must_carry_the_human_fields_in_the_default_mode(tmp_path):
    fails(check(tmp_path, entry(drop=("review_escaped",))), "review_escaped is missing")


def test_old_entries_predate_the_fields(tmp_path):
    v2 = entry(design="orchestration-skill-v2 (session: m)", review=False, drop=("post_delivery_fixes",))
    stub = "## 2026-12-24 11:44 -03:00 — INFRA-009\n- Metrics:\n  - card: INFRA-009\n"
    ok(check(tmp_path, v2, stub))


def test_default_mode_does_not_judge_outcome_proofs_or_completeness_of_past_entries(tmp_path):
    ok(check(tmp_path, entry(outcome="pending-platform-proof", drop=("acceptance",))))


def test_the_templates_own_example_entry_is_not_an_entry():
    # The header of the template holds a fenced example with placeholder headings and values.
    result = subprocess.run([sys.executable, str(SCRIPT), "--session", str(TEMPLATE)], capture_output=True, text=True)
    assert result.returncode == 1 and "no entry found" in result.stdout
    assert subprocess.run([sys.executable, str(SCRIPT), str(TEMPLATE)], capture_output=True, text=True).returncode == 0


def test_lines_in_a_code_fence_are_ignored(tmp_path):
    fenced = entry() + "```\n- Human proof: nonsense\n```\n"
    ok(check(tmp_path, fenced))


def test_output_names_file_line_and_entry(tmp_path):
    result = check(tmp_path, entry(fixes="0"), session=True)
    assert result.stdout.startswith(f"{tmp_path / 'SESSION_LOG.md'}:")
    assert "2026-12-25 21:19 -03:00 — INFRA-018: post_delivery_fixes" in result.stdout


def test_missing_file_and_unknown_option_exit_two(tmp_path):
    assert subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "nope.md")], capture_output=True, text=True).returncode == 2
    assert subprocess.run([sys.executable, str(SCRIPT), "--bogus"], capture_output=True, text=True).returncode == 2


def test_realistic_entries_of_the_three_deviations(tmp_path):
    """Shapes seen in practice: a `pending:` marker, a missing proof line, human fields filled by the session."""
    a = entry(heading="2026-12-25 19:00 -03:00 — INFRA-016", outcome="pending-platform-proof",
              proofs=["AC-3 — pending: run the capture after merge"])
    b = entry(heading="2026-12-25 20:41 -03:00 — INFRA-017", outcome="pending-platform-proof")
    c = entry(heading="2026-12-25 21:19 -03:00 — INFRA-018", outcome="pending-platform-proof",
              proofs=["AC-3 — human:"], fixes="0", escaped="0")
    ok(check(tmp_path, a, b, c))  # format only: these are fine for CI once a human has edited them
    for log, fragment in ((a, "Human proof value"), (b, "pending-platform-proof needs"), (c, "human-only")):
        fails(check(tmp_path, log, session=True), fragment)


# ---------- tdd (design orchestration-skill-v4) ----------

@pytest.mark.parametrize("value", ["red-proven", "exempt", "missing"])
def test_tdd_values_pass(tmp_path, value):
    ok(check(tmp_path, entry(tdd=value), session=True))


def test_v4_entry_without_tdd_fails_session(tmp_path):
    fails(check(tmp_path, entry(tdd=None), session=True), "tdd is missing")


def test_v3_entry_needs_no_tdd(tmp_path):
    ok(check(tmp_path, entry(design="orchestration-skill-v3 (session: claude-sonnet-5-5)", tdd=None), session=True))
    ok(check(tmp_path, entry(design="orchestration-skill-v3 (session: claude-sonnet-5-5)", tdd=None)))


def test_unknown_tdd_value_fails_both_modes(tmp_path):
    fails(check(tmp_path, entry(tdd="green")), "tdd is `green`")
    fails(check(tmp_path, entry(tdd="green"), session=True), "tdd is `green`")


def test_empty_tdd_fails_session(tmp_path):
    fails(check(tmp_path, entry(tdd=""), session=True), "tdd is empty")
