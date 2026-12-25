"""The code-review gate reads the same everywhere: agent, QA split, skill, references, template."""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL = REPO_ROOT / ".claude" / "skills" / "orchestrate"
REVIEWER = (REPO_ROOT / ".claude" / "agents" / "code-reviewer.md").read_text()
QA = (REPO_ROOT / ".claude" / "agents" / "product-qa-reviewer.md").read_text()
DELIVERY = (SKILL / "reference" / "delivery.md").read_text()

SAMPLE = """REVIEW: CHANGES-REQUESTED
ROUND: 1
FINDINGS: blocker=1 major=1 minor=1 doubt=1
- [BLOCKER] src/pay.ts:42 — logs the card number — PII in logs — log the last four only — owner: backend-architect
- [MAJOR] src/pay.ts:80 — refund path has no test — regression risk — add a test — owner: backend-architect
- [MINOR] src/pay.ts:3 — misleading name — readability — rename — owner: backend-architect
- [DOUBT] src/pay.ts:90 — retry in-process or queue — latency vs. complexity — queue — owner: human
RISK: money, personal-data
"""

VERDICT = re.compile(r"^REVIEW: (APPROVED|CHANGES-REQUESTED|SKIPPED \(.+\))$")
COUNTS = re.compile(r"^FINDINGS: blocker=(\d+) major=(\d+) minor=(\d+) doubt=(\d+)$")
FINDING = re.compile(r"^- \[(BLOCKER|MAJOR|MINOR|DOUBT)\] (\S+:\d+) — (.+) — (.+) — (.+) — owner: (\S+)$")


def parse(block: str) -> dict:
    lines = block.splitlines()
    counts = COUNTS.match(lines[2])
    findings = [m for m in map(FINDING.match, lines[3:]) if m]
    return {"verdict": VERDICT.match(lines[0]).group(1), "round": int(lines[1].removeprefix("ROUND: ")),
            "counts": tuple(map(int, counts.groups())), "findings": findings, "risk": lines[-1]}


def test_the_documented_output_block_is_parseable_and_consistent():
    parsed = parse(SAMPLE)
    assert parsed["verdict"] == "CHANGES-REQUESTED" and parsed["round"] == 1
    kinds = [f.group(1) for f in parsed["findings"]]
    assert parsed["counts"] == (kinds.count("BLOCKER"), kinds.count("MAJOR"), kinds.count("MINOR"), kinds.count("DOUBT"))
    assert parsed["risk"].startswith("RISK: ")
    for line in ("REVIEW: APPROVED | CHANGES-REQUESTED | SKIPPED (<reason>)", "ROUND: <1|2>",
                 "FINDINGS: blocker=<n> major=<n> minor=<n> doubt=<n>", "RISK: <comma-separated"):
        assert line in REVIEWER


def test_review_findings_metric_is_the_findings_line_of_round_one():
    """What the session records as `review_findings` is the FINDINGS counts, in the same key order."""
    counts = COUNTS.match(SAMPLE.splitlines()[2]).groups()
    assert "blocker=%s major=%s minor=%s doubt=%s" % counts == SAMPLE.splitlines()[2].removeprefix("FINDINGS: ")
    assert "`blocker=<n> major=<n> minor=<n> doubt=<n>`" in (REPO_ROOT / "SESSION_LOG.md.template").read_text()


def test_reviewer_never_reads_the_plan_or_reports():
    assert re.search(r"Never read:\*\* `PLAN.md`", REVIEWER)
    assert "Never `PLAN.md`" in DELIVERY and "specialist's report" in DELIVERY


def test_delivery_has_the_review_section_between_qa_loop_and_push():
    order = [DELIVERY.index(h) for h in ("## QA loop, capped", "## Code review", "## Push and draft PR")]
    assert order == sorted(order)
    for needle in ("max", "round 2", "stop and ask the human", "SKIPPED", "fix(<ID>): address review findings",
                   "## Risk summary", "Verdict:", "Ready is not approval"):
        assert needle in DELIVERY, needle
    assert DELIVERY.index("## Risk summary") < DELIVERY.index("## Code review\n   Verdict") < DELIVERY.index("## Card\n")


def test_every_flow_listing_mentions_the_review():
    for name in ("SKILL.md", "reference/triage.md", "reference/session-protocol.md", "reference/planning.md"):
        assert "ode review" in (SKILL / name).read_text() or "code-reviewer" in (SKILL / name).read_text(), name


def test_qa_no_longer_owns_general_code_review():
    for gone in ("readability, maintainability", "architectural alignment", "guardian of simplicity and code quality"):
        assert gone not in QA.replace("(correctness, security, readability, maintainability, architectural alignment)", "")
    assert "code-reviewer" in QA
    description = re.search(r'^description: "(.*)"$', QA, flags=re.M).group(1)
    assert "readability" not in description and "code review" not in description.lower()
    for kept in ("acceptance criteria", "Definition of Done", "Context freshness", "Scope Guard", "mutation testing"):
        assert kept in QA, kept


def test_claude_md_states_the_gate_briefly():
    claude = (REPO_ROOT / "CLAUDE.md").read_text()
    assert "code-reviewer" in claude and "Ready is not approval" in claude
    assert len(claude.split()) <= 1146
