"""The /assess-pipeline skill and the deterministic pipeline it drives.

The judgement part is an LLM's, so the tests pin what can be pinned: the skill's guardrails and its
coverage of every baseline ID, and an end-to-end run of the scripted half (check-pipeline.py, then
review-inbox.py add) the way the skill instructs, including a re-run that adds nothing."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL = REPO_ROOT / ".claude" / "skills" / "assess-pipeline" / "SKILL.md"
BASELINE = REPO_ROOT / "docs" / "pipeline-baseline.md"
CHECK = REPO_ROOT / "scripts" / "check-pipeline.py"
INBOX = REPO_ROOT / "scripts" / "review-inbox.py"
FIXTURES = REPO_ROOT / "tests" / "check_pipeline" / "fixtures"
ROW_RE = re.compile(r"^\|\s*`(PIPE-[A-Z0-9]+-[0-9]{2})`\s*\|\s*(core|recommended|optional)\s*\|", re.MULTILINE)
GROUP_RE = re.compile(r"`(PIPE-[A-Z0-9]+)-(\d\d)`((?:\s*,?\s*(?:and\s+)?`-\d\d`(?:\s*\(core\))?)*)")


def skill_text() -> str:
    return SKILL.read_text()


def ids_named_by_skill() -> set[str]:
    found = set()
    for area, number, rest in GROUP_RE.findall(skill_text()):
        found.add(f"{area}-{number}")
        found |= {f"{area}-{n}" for n in re.findall(r"`-(\d\d)`", rest)}
    return found


def test_skill_is_user_invoked_only_and_named_after_its_directory():
    head = skill_text().split("---")[1]
    assert re.search(r"^name: assess-pipeline$", head, re.MULTILINE)
    assert re.search(r"^disable-model-invocation: true$", head, re.MULTILINE)
    assert "Runs only when the human invokes it" in skill_text()


def test_every_baseline_principle_is_covered_by_the_script_or_the_skill():
    spec_ids = {m.group(1) for m in ROW_RE.finditer(BASELINE.read_text())}
    namespace: dict = {}
    exec(compile(re.search(r"^CHECKED = \[.*?\]", CHECK.read_text(), re.MULTILINE | re.DOTALL).group(0), "x", "exec"), namespace)
    covered = set(namespace["CHECKED"]) | ids_named_by_skill()
    assert spec_ids - covered == set()
    assert covered - spec_ids == set()  # and the skill names no ID the baseline does not define


def test_skill_states_the_guardrails_the_human_decided():
    text = re.sub(r"\s+", " ", skill_text())
    for needle in (
        "read-only, with one exception", "REVIEW_INBOX.md", "scripts/review-inbox.py add",
        "Never create a card", "nothing here is an obligation", "triage decides",
        "`core` gap → severity `MAJOR`", "`recommended` gap → `MINOR`", "`optional` gap → not captured",
        "`BLOCKER` is never used", "--source baseline", "met (by decision)", "CONTEXT.md` §6",
        "running the assessment again adds nothing new", "scripts/check-pipeline.py --json",
        "Never read or print the value of a secret", "no `gh` call",
    ):
        assert needle.lower() in text.lower(), needle
    for status in ("met", "gap", "unknown", "not applicable"):
        assert f"`{status}`" in text


def test_skill_names_its_statuses_effort_sizes_and_table_grouping():
    text = re.sub(r"\s+", " ", skill_text())
    assert "(`S` or `M`)" in text and "grouped by level" in text and "`ID | status | evidence (file:line) | effort`" in text


# ---- the scripted half, end to end

def run(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=cwd)


def capture(project: Path) -> list[str]:
    """What the skill does after check-pipeline.py: one `add --source baseline` per core violation."""
    data = json.loads(run(str(CHECK), "--json", str(project), cwd=project).stdout)
    tally = []
    for v in data["violations"]:
        text = f"{v['id']} {v['message']} — a core rule of the baseline — fix it (effort S)"
        result = run(str(INBOX), "add", "--source", "baseline", "--severity", "MAJOR", "--card", "-", "--ref", "-",
                     "--where", f"{v['file']}:{v['line']}", "--text", text, cwd=project)
        assert result.returncode == 0, result.stderr
        tally.append(result.stdout.strip())
    return tally


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    src = FIXTURES / "pr_target" / ".github" / "workflows" / "label.yml"
    (tmp_path / ".github" / "workflows" / "label.yml").write_text(src.read_text())
    (tmp_path / "REVIEW_INBOX.md").write_text((REPO_ROOT / "REVIEW_INBOX.md.template").read_text())
    return tmp_path


def inbox_items(project: Path) -> list[str]:
    return [l for l in (project / "REVIEW_INBOX.md").read_text().splitlines() if l.startswith("- RI-")]


def test_pull_request_target_workflow_becomes_one_major_baseline_item(project):
    capture(project)
    (item,) = inbox_items(project)
    assert " | baseline | MAJOR | - | - | " in item and "PIPE-WFSEC-02" in item and ".github/workflows/label.yml:3" in item


def test_running_the_assessment_again_adds_nothing_and_marks_nothing_repeated(project):
    first = capture(project)
    second = capture(project)
    assert "added" in first[0] and "skipped" in second[0]
    assert len(inbox_items(project)) == 1 and "repeated" not in inbox_items(project)[0]
    status = run(str(INBOX), "status", cwd=project).stdout
    assert "triage due" not in status and "baseline=1" in status


def test_a_gap_the_human_discarded_is_not_captured_again(project):
    capture(project)
    run(str(INBOX), "triage", "RI-001", "--discarded", "decided in CONTEXT.md section 6", cwd=project)
    assert "skipped" in capture(project)[0]
    assert len(inbox_items(project)) == 1


def test_a_clean_project_captures_nothing(tmp_path):
    (tmp_path / "REVIEW_INBOX.md").write_text((REPO_ROOT / "REVIEW_INBOX.md.template").read_text())
    clean = FIXTURES / "clean" / ".github"
    target = tmp_path / ".github"
    subprocess.run(["cp", "-R", str(clean), str(target)], check=True)
    assert capture(tmp_path) == [] and inbox_items(tmp_path) == []
