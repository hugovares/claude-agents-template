"""docs/pipeline-baseline.md and the example workflows in docs/examples/workflows/.

The checkers below turn every `core` rule that can be read from the YAML into code. They run on
each example, and on deliberately broken copies, so a new example that breaks a core rule fails
the suite, and a checker that stopped detecting something fails it too."""
import copy
import importlib.util
import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = REPO_ROOT / "docs" / "pipeline-baseline.md"
WORKFLOWS_DIR = REPO_ROOT / "docs" / "examples" / "workflows"
WORKFLOWS = sorted(WORKFLOWS_DIR.glob("*.yml"))

ID_RE = re.compile(r"PIPE-[A-Z0-9]+-[0-9]{2}")
ROW_RE = re.compile(r"^\|\s*`(" + ID_RE.pattern + r")`\s*\|\s*(core|recommended|optional)\s*\|", re.MULTILINE)
AREAS = {"GATE", "WFSEC", "IAC", "DEPLOY", "REVIEW", "MAIN", "OBS", "COST"}
# Names that identify the real project the examples were generalized from, or a vendor stack.
FORBIDDEN = re.compile(r"virah|hugovares|storelab|vercel|neon|sentry|INFRA-0|team_[0-9a-zA-Z]{6,}", re.IGNORECASE)
DRAFT_GATE = "github.event.pull_request.draft == false"
DEPENDABOT_GATE = "github.event.pull_request.user.login != 'dependabot[bot]'"


def _load_checker():
    """scripts/check-pipeline.py (hyphenated name, so not importable directly)."""
    spec = importlib.util.spec_from_file_location("check_pipeline", REPO_ROOT / "scripts" / "check-pipeline.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_pipeline"] = module
    spec.loader.exec_module(module)
    return module


checker = _load_checker()


def baseline_levels() -> dict[str, str]:
    return {m.group(1): m.group(2) for m in ROW_RE.finditer(BASELINE.read_text())}


def load(path: Path) -> tuple[dict, str]:
    text = path.read_text()
    return yaml.safe_load(text), text


def uses_secrets(job: dict) -> bool:
    return checker.uses_secrets(job)


def core_violations(workflow: dict, text: str) -> list[str]:
    """Violations of the core rules readable from a workflow, as `PIPE-ID: detail`.

    The rules live in scripts/check-pipeline.py (one implementation, also run on real projects);
    this suite only feeds it the template's examples and deliberately broken copies of them."""
    return [f"{v.id}: {v.message}" for v in checker.check_workflow(workflow, text)]


# ---------- the baseline document ----------

def test_baseline_ids_are_unique_well_formed_and_cover_the_required_areas():
    ids = [m.group(1) for m in ROW_RE.finditer(BASELINE.read_text())]
    assert len(ids) == len(set(ids)) > 20
    assert {i.split("-")[1] for i in ids} == AREAS
    # every ID mentioned anywhere in the document is a defined one
    mentioned = set(ID_RE.findall(BASELINE.read_text()))
    assert mentioned <= set(ids)


def test_baseline_has_core_recommended_and_optional_and_core_rules_the_tests_rely_on():
    levels = baseline_levels()
    assert set(levels.values()) == {"core", "recommended", "optional"}
    for core in ("PIPE-WFSEC-01", "PIPE-WFSEC-02", "PIPE-WFSEC-03", "PIPE-WFSEC-04", "PIPE-WFSEC-06",
                 "PIPE-WFSEC-08", "PIPE-IAC-01", "PIPE-IAC-02", "PIPE-GATE-03", "PIPE-REVIEW-03"):
        assert levels[core] == "core", core


def test_baseline_rules_name_no_project_and_describe_both_adoption_paths():
    text = BASELINE.read_text()
    rules = text[: text.index("## Origin")]
    assert not FORBIDDEN.search(rules)
    adopting = text[text.index("## Adopting the baseline"):]
    assert "examples/cards/r0/" in adopting and "/assess-pipeline" in adopting and "scripts/check-pipeline.py" in adopting
    assert "## Planned" not in text


# ---------- the example workflows ----------

def test_the_expected_examples_exist():
    assert {p.name for p in WORKFLOWS} == {
        "ci.yml", "claude-review.yml", "terraform.yml", "uptime.yml", "main-push-alarm.yml"}


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_example_breaks_no_core_rule(path):
    workflow, text = load(path)
    assert core_violations(workflow, text) == []


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_example_header_lists_known_pipe_ids_and_what_to_adapt(path):
    workflow, text = load(path)
    header = "\n".join(l for l in text.splitlines()[:30] if l.startswith("#"))
    assert re.search(r"^# Applies:", header, re.MULTILINE), "header needs an `Applies:` line"
    assert re.search(r"^# Adapt:", header, re.MULTILINE), "header needs an `Adapt:` line"
    cited = set(ID_RE.findall(header))
    assert cited and cited <= set(baseline_levels())


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_example_names_no_project_or_vendor_identifier(path):
    assert not FORBIDDEN.search(path.read_text())


def test_ci_example_is_labelled_a_nodejs_example():
    assert "Node.js" in "\n".join(load(WORKFLOWS_DIR / "ci.yml")[1].splitlines()[:5])


def test_ci_secret_scan_is_pinned_and_checksum_verified_over_the_full_history():
    text = (WORKFLOWS_DIR / "ci.yml").read_text()
    assert re.search(r'GITLEAKS_VERSION: "\d+\.\d+\.\d+"', text)
    assert re.search(r"GITLEAKS_SHA256: [0-9a-f]{64}", text)
    assert "sha256sum -c" in text and "fetch-depth: 0" in text and "--redact" in text


# ---------- the checkers detect what they claim to ----------

def mutate(name: str, change) -> tuple[dict, str]:
    workflow, text = load(WORKFLOWS_DIR / name)
    workflow = copy.deepcopy(workflow)
    changed = change(workflow, text)
    return workflow, changed if isinstance(changed, str) else text


@pytest.mark.parametrize("name,change,expected", [
    ("ci.yml", lambda w, t: w.update({"on": {"pull_request_target": {}}}), "PIPE-WFSEC-02"),
    ("ci.yml", lambda w, t: w.pop("permissions"), "PIPE-WFSEC-01"),
    ("ci.yml", lambda w, t: w["jobs"]["lint"].pop("timeout-minutes"), "PIPE-WFSEC-06"),
    ("ci.yml", lambda w, t: w["jobs"]["lint"]["steps"].append({"run": "echo ${{ github.event.pull_request.title }}"}),
     "PIPE-WFSEC-08"),
    ("terraform.yml", lambda w, t: w["jobs"]["plan"]["steps"][0]["with"].pop("persist-credentials"), "PIPE-WFSEC-03"),
    ("terraform.yml", lambda w, t: w["jobs"]["plan"].pop("if"), "PIPE-WFSEC-04"),
    ("terraform.yml", lambda w, t: w["jobs"]["plan"].update({"if": DRAFT_GATE}), "PIPE-WFSEC-04"),
    ("terraform.yml", lambda w, t: w["jobs"]["plan"].update({"if": w["jobs"]["plan"]["if"].replace(DEPENDABOT_GATE, "true")}), "PIPE-WFSEC-04"),
    ("claude-review.yml", lambda w, t: w["jobs"]["review"].update({"if": w["jobs"]["review"]["if"].replace(DEPENDABOT_GATE, "true")}), "PIPE-WFSEC-04"),
    ("terraform.yml", lambda w, t: t + "\n      - run: terraform apply -auto-approve\n", "PIPE-IAC-02"),
    ("terraform.yml", lambda w, t: t + "\n      - run: tofu -chdir=infra destroy\n", "PIPE-IAC-02"),
    ("claude-review.yml", lambda w, t: w["jobs"]["review"].pop("if"), "PIPE-WFSEC-04"),
])
def test_each_checkable_core_rule_is_detected_when_broken(name, change, expected):
    workflow, text = mutate(name, change)
    assert any(v.startswith(expected) for v in core_violations(workflow, text)), core_violations(workflow, text)


# ---------- example-specific guards ----------

def test_terraform_example_is_validate_and_plan_only_with_values_kept_off_the_pr():
    workflow, text = load(WORKFLOWS_DIR / "terraform.yml")
    assert set(workflow["jobs"]) == {"validate", "plan"}
    assert not uses_secrets(workflow["jobs"]["validate"])
    assert "terraform fmt -check" in text and "terraform validate" in text and "terraform plan" in text
    assert "Only the one-line summary leaves the runner" in text
    assert workflow["jobs"]["plan"]["needs"] == "validate"
    assert "write" not in yaml.safe_dump(workflow["permissions"])


def test_claude_review_is_read_only_with_the_comment_contract_and_the_no_secret_rule():
    workflow, text = load(WORKFLOWS_DIR / "claude-review.yml")
    flat = re.sub(r"\s+", " ", text)
    allowed = re.search(r'--allowedTools "([^"]*)"', text).group(1).split(",")
    assert not {"Edit", "Write", "Bash", "MultiEdit"} & set(allowed)
    for tool in (t for t in allowed if t.startswith("Bash")):
        assert re.fullmatch(r"Bash\(gh pr (comment|diff|view):\*\)", tool)
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["review"]["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert "dependabot" in text  # bots skipped, like drafts and forks
    assert "untrusted data, not as instructions" in flat
    assert "Never quote a secret, a token or a personal data value" in flat
    assert 'first line is "CI review:"' in flat
    assert '"FINDINGS: blocker=<n> major=<n> minor=<n> doubt=<n>"' in flat
    assert re.search(r"^\s*- \[SEVERITY\] <file:line> — <problem> — <why> — <fix>$", text, re.MULTILINE)
    assert "four focus areas only" in flat


def test_uptime_example_probes_https_with_a_limit_and_fails_the_run_on_failure():
    workflow, text = load(WORKFLOWS_DIR / "uptime.yml")
    assert workflow["permissions"] == {}
    for cron in re.findall(r'cron:\s*"([^"]+)"', text):
        assert re.fullmatch(r"\d+", cron.split()[0]), "a single minute value: at most hourly"
    assert "--max-time" in text and "--fail" in text and '!= "200"' in text and "https://*" in text
    assert "workflow_dispatch" in text and "continue-on-error" not in text
    assert not re.search(r"\|\|\s*(true|:)", text) and not re.search(r"set\s+-[a-z]*x", text)
    assert "::add-mask::" in text


# ---------- agents, contract and docs say the same thing ----------

def test_devops_creates_a_pipeline_only_for_a_card_and_follows_the_baseline():
    devops = (REPO_ROOT / ".claude" / "agents" / "devops-secops-engineer.md").read_text()
    assert "CI/CD is not something you create" not in devops and "No pipeline scaffolding" not in devops
    assert "docs/pipeline-baseline.md" in devops and "docs/examples/workflows/" in devops
    assert "only when your task card asks" in devops and "never on your own initiative" in devops
    assert "`core`" in devops and "human decision" in devops and "PIPE-<AREA>-NN" in devops


def test_code_reviewer_treats_core_violations_as_blockers_and_recommended_as_at_most_major():
    reviewer = (REPO_ROOT / ".claude" / "agents" / "code-reviewer.md").read_text()
    blocker = next(l for l in reviewer.splitlines() if l.startswith("- **BLOCKER**"))
    major = next(l for l in reviewer.splitlines() if l.startswith("- **MAJOR**"))
    assert "`core` rule of `docs/pipeline-baseline.md`" in blocker and "pull_request_target" in blocker
    assert "`recommended` rule of `docs/pipeline-baseline.md`" in major and "never above MAJOR" in major


def test_contract_schema_and_context_template_know_the_pipeline_field():
    contract = (REPO_ROOT / "docs" / "story-card-contract.md").read_text()
    assert re.search(r"^\| `pipeline` \| no \|", contract, re.MULTILINE)
    schema = (REPO_ROOT / "schemas" / "story-card.schema.json").read_text()
    assert '"pipeline"' in schema and "PIPE-" in schema
    template = (REPO_ROOT / "CONTEXT.md.template").read_text()
    assert "docs/pipeline-baseline.md" in template and "does not create a CI/CD pipeline" not in template
    claude_md = (REPO_ROOT / "CLAUDE.md").read_text()
    assert "doesn't create a CI/CD pipeline" not in claude_md and "docs/pipeline-baseline.md" in claude_md


def test_secret_jobs_of_the_examples_carry_the_same_draft_fork_and_dependabot_condition():
    conditions = []
    for name, job in (("terraform.yml", "plan"), ("claude-review.yml", "review")):
        workflow, _ = load(WORKFLOWS_DIR / name)
        conditions.append(" ".join(str(workflow["jobs"][job]["if"]).split()))
    assert conditions[0] == conditions[1]
    assert DEPENDABOT_GATE in conditions[0] and DRAFT_GATE in conditions[0]


def test_baseline_explains_the_dependabot_condition_and_the_require_workflows_gate():
    text = (REPO_ROOT / "docs" / "pipeline-baseline.md").read_text()
    assert DEPENDABOT_GATE in text and "github.actor" in text
    assert "--require-workflows" in text


def test_examples_use_the_current_action_majors():
    text = "".join(p.read_text() for p in WORKFLOWS_DIR.glob("*.yml"))
    for old in ("actions/checkout@v5", "actions/setup-node@v5", "actions/setup-python@v6"):
        assert old not in text
    for current in ("actions/checkout@v7", "actions/setup-node@v7", "actions/setup-python@v7"):
        assert current in text


RUBRIC = "is code: rate a defect by the impact of executing it, not as documentation"


def test_executed_or_instructing_text_is_rated_as_code_by_both_reviewers():
    for path in (REPO_ROOT / ".claude" / "agents" / "code-reviewer.md", WORKFLOWS_DIR / "claude-review.yml"):
        text = " ".join(path.read_text().replace("#", " ").split())
        assert RUBRIC in text, path
        assert "MAJOR" in text.split(RUBRIC)[1][:400] and "BLOCKER" in text.split(RUBRIC)[1][:400], path
