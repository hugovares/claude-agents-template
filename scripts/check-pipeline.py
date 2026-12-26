#!/usr/bin/env python3
"""Deterministic check of GitHub workflows against the `core` rules of docs/pipeline-baseline.md.

Only the core rules that can be read from the workflow text or YAML are checked here:

  PIPE-WFSEC-01  top-level `permissions` set, and none of them a write scope
  PIPE-WFSEC-02  no `pull_request_target` trigger
  PIPE-WFSEC-03  `actions/checkout` in a job with secrets or a write token: persist-credentials false
  PIPE-WFSEC-04  a job with secrets on `pull_request` skips drafts, forks and Dependabot PRs
  PIPE-WFSEC-06  every job sets `timeout-minutes`
  PIPE-WFSEC-08  no `${{ ... }}` expression inside a `run` script
  PIPE-IAC-02    no terraform/tofu apply or destroy in a workflow
  PIPE-GATE-03   when a workflow runs gitleaks: full history, redacted output, checksum, no `latest`
  PIPE-REVIEW-03 an AI reviewer on pull_request (claude-code-action): read-only tools and token,
                 untrusted input named in the prompt

Everything else in the baseline needs judgement or evidence outside the workflows (state files in
git, plan output, the absence of a scanner, ...): that is the /assess-pipeline skill's job, not this
script's. `checked` and `not_checked_core` in the --json output say which is which.

Usage: check-pipeline.py [--json] [--require-workflows] [PATH ...]
  PATH  a project root (its .github/workflows/*.yml|*.yaml), a directory of workflow files, or a
        workflow file. Default: the current directory.
Output: one line per violation, `file:line: PIPE-ID: problem`; --json prints one JSON object.
Exit code: 0 — it reports, it never blocks (2 for an unknown option). A workflow that cannot be
parsed is reported on stderr (and under `errors` in --json), not as a violation. One exception:
--require-workflows turns "no workflow found" into an error (exit 1, also under `errors`). A CI gate
must pass it: without it a wrong path finds nothing and the gate passes vacuously. The default
stays quiet for projects that have no CI yet.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

try:
    import yaml
except ImportError as exc:  # PyYAML lives in the project venv (requirements-dev.txt)
    sys.exit(f"check-pipeline.py: missing module '{exc.name}': run with .venv/bin/python")

CHECKED = ["PIPE-WFSEC-01", "PIPE-WFSEC-02", "PIPE-WFSEC-03", "PIPE-WFSEC-04", "PIPE-WFSEC-06",
           "PIPE-WFSEC-08", "PIPE-IAC-02", "PIPE-GATE-03", "PIPE-REVIEW-03"]
# Core rules this script cannot decide: the skill assesses them from the repository.
NOT_CHECKED_CORE = ["PIPE-IAC-01", "PIPE-IAC-06", "PIPE-DEPLOY-02", "PIPE-OBS-02", "PIPE-MAIN-01",
                    "PIPE-GATE-03 (a workflow with no secret scan at all)"]

APPLY_RE = re.compile(r"\b(terraform|tofu)\b[^\n]*\b(apply|destroy)\b", re.IGNORECASE)
DRAFT_GATE = "github.event.pull_request.draft == false"
FORK_GATE = "github.event.pull_request.head.repo.full_name == github.repository"
# GitHub passes no repository secrets to Dependabot-triggered runs. The PR author, not github.actor.
DEPENDABOT_GATE = "github.event.pull_request.user.login != 'dependabot[bot]'"
WRITE_TOKENS = ("write", "write-all")
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SAFE_BASH_RE = re.compile(r"Bash\(gh pr (comment|diff|view):\*\)")


@dataclass
class Violation:
    file: str
    line: int
    id: str
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.id}: {self.message}"


class Lines:
    """Line numbers of YAML nodes, found by path (keys and list indexes) in the original text."""

    def __init__(self, text: str):
        try:
            self.root = yaml.compose(text)
        except yaml.YAMLError:
            self.root = None
        self.text = text

    def of(self, *path) -> int:
        """Line of the deepest node of `path` that exists (1 when none)."""
        node, line = self.root, 1
        for key in path:
            if node is None:
                break
            if isinstance(node, yaml.MappingNode):
                found = next(((k, v) for k, v in node.value if self._key(k) == key), None)
                if found is None:
                    break
                line, node = found[0].start_mark.line + 1, found[1]
            elif isinstance(node, yaml.SequenceNode) and isinstance(key, int) and key < len(node.value):
                node = node.value[key]
                line = node.start_mark.line + 1
            else:
                break
        return line

    @staticmethod
    def _key(node) -> object:
        value = getattr(node, "value", None)
        return True if value == "on" else value  # PyYAML reads the bare key `on` as True

    def first_match(self, pattern: re.Pattern) -> int:
        """Line of the first non-comment line matching `pattern` (1 when none)."""
        for number, raw in enumerate(self.text.splitlines(), 1):
            if not raw.lstrip().startswith("#") and pattern.search(raw):
                return number
        return 1


def triggers(workflow: dict) -> dict:
    on = workflow.get("on", workflow.get(True))  # PyYAML reads the bare key `on` as True
    return on if isinstance(on, dict) else {k: None for k in (on if isinstance(on, list) else [on])}


def trigger_key(workflow: dict) -> object:
    return "on" if "on" in workflow else True


def uses_secrets(job: dict) -> bool:
    text = yaml.safe_dump(job)
    return "secrets." in text or "github.token" in text


def permission_scopes(permissions) -> list[str]:
    """Values of a `permissions` block, or [the string] for read-all/write-all."""
    if isinstance(permissions, dict):
        return [str(v) for v in permissions.values()]
    return [str(permissions)] if permissions is not None else []


def has_write_token(workflow: dict, job: dict) -> bool:
    permissions = job["permissions"] if "permissions" in job else workflow.get("permissions")
    return any(v in WRITE_TOKENS for v in permission_scopes(permissions))


def steps_of(job: dict) -> list[dict]:
    steps = job.get("steps")
    return [s for s in steps if isinstance(s, dict)] if isinstance(steps, list) else []


def check_workflow(workflow: dict, text: str, file: str = "<workflow>") -> list[Violation]:
    """Violations of the checkable core rules in one parsed workflow (and its text), by line."""
    lines = Lines(text)
    found: list[Violation] = []

    def add(rule: str, line: int, message: str) -> None:
        found.append(Violation(file, line, rule, message))

    on = triggers(workflow)
    tkey = trigger_key(workflow)
    if "pull_request_target" in on:
        add("PIPE-WFSEC-02", lines.of(tkey, "pull_request_target"), "uses pull_request_target")
    if "permissions" not in workflow:
        add("PIPE-WFSEC-01", 1, "no top-level permissions")
    elif any(v in WRITE_TOKENS for v in permission_scopes(workflow["permissions"])):
        add("PIPE-WFSEC-01", lines.of("permissions"),
            "top-level permissions grant a write scope: widen only in the job that needs it")
    if APPLY_RE.search("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))):
        add("PIPE-IAC-02", lines.first_match(APPLY_RE), "contains terraform/tofu apply or destroy")
    jobs = workflow.get("jobs") if isinstance(workflow.get("jobs"), dict) else {}
    for name, job in jobs.items():
        if not isinstance(job, dict):
            continue
        job_line = lines.of("jobs", name)
        if "timeout-minutes" not in job and "uses" not in job:  # a reusable-workflow job can't set it
            add("PIPE-WFSEC-06", job_line, f"job {name} has no timeout-minutes")
        secrets = uses_secrets(job)
        write = has_write_token(workflow, job)
        for index, step in enumerate(steps_of(job)):
            run = step.get("run", "")
            if isinstance(run, str) and "${{" in run:
                add("PIPE-WFSEC-08", lines.of("jobs", name, "steps", index, "run"),
                    f"job {name} interpolates an expression into a run script: pass it through env")
            if str(step.get("uses", "")).startswith("actions/checkout") and (secrets or write):
                if (step.get("with") or {}).get("persist-credentials") is not False:
                    add("PIPE-WFSEC-03", lines.of("jobs", name, "steps", index),
                        f"job {name} checks out with credentials and uses secrets or a write token")
        if "pull_request" in on and secrets:
            gate = str(job.get("if", ""))
            if DRAFT_GATE not in gate or FORK_GATE not in gate or DEPENDABOT_GATE not in gate:
                add("PIPE-WFSEC-04", lines.of("jobs", name, "if") if "if" in job else job_line,
                    f"job {name} uses secrets on pull_request without the draft, fork and Dependabot gate")
        check_secret_scan(workflow, name, job, lines, add)
        if "pull_request" in on:
            check_ai_reviewer(workflow, name, job, lines, add)
    return found


def check_secret_scan(workflow, name, job, lines, add) -> None:
    """PIPE-GATE-03, for a job whose `run` steps call gitleaks."""
    runs = "\n".join(str(s.get("run", "")) for s in steps_of(job))
    if not re.search(r"\bgitleaks\b", runs):
        return
    job_text = yaml.safe_dump(job)
    line = lines.of("jobs", name)
    if re.search(r"gitleaks[^\n]*latest|latest[^\n]*gitleaks", job_text, re.IGNORECASE):
        add("PIPE-GATE-03", line, f"job {name} runs a gitleaks version that is not pinned (latest)")
    elif not re.search(r"\d+\.\d+\.\d+", job_text):
        add("PIPE-GATE-03", line, f"job {name} runs gitleaks with no exact version")
    if not re.search(r"(sha256sum|shasum\s+-a\s+256)[^\n]*(-c|--check)\b", runs):
        add("PIPE-GATE-03", line, f"job {name} does not verify the gitleaks download against a SHA-256 checksum")
    if not any(str(s.get("uses", "")).startswith("actions/checkout") and str((s.get("with") or {}).get("fetch-depth")) == "0"
               for s in steps_of(job)):
        add("PIPE-GATE-03", line, f"job {name} does not scan the full git history (checkout without fetch-depth: 0)")
    if "--redact" not in runs:
        add("PIPE-GATE-03", line, f"job {name} prints gitleaks findings without --redact")


def allowed_tools(step: dict) -> list[str] | None:
    """Tools a claude-code-action step may use, or None when it sets no list."""
    with_ = step.get("with") or {}
    raw = str(with_.get("allowed_tools", "")) + " " + str(with_.get("claude_args", ""))
    match = re.search(r'--allowedTools\s+(?:"([^"]*)"|\'([^\']*)\'|(\S+))', raw)
    listed = (match.group(1) or match.group(2) or match.group(3)) if match else str(with_.get("allowed_tools", "")) or None
    return [t.strip() for t in listed.split(",") if t.strip()] if listed else None


def check_ai_reviewer(workflow, name, job, lines, add) -> None:
    """PIPE-REVIEW-03, for a job that runs claude-code-action on a pull_request workflow."""
    for index, step in enumerate(steps_of(job)):
        if not str(step.get("uses", "")).startswith("anthropics/claude-code-action"):
            continue
        line = lines.of("jobs", name, "steps", index)
        tools = allowed_tools(step)
        if tools is None:
            add("PIPE-REVIEW-03", line, f"job {name}: the AI reviewer sets no allowed tools, so it cannot be shown read-only")
        else:
            bad = [t for t in tools if t in EDIT_TOOLS or t == "Bash" or (t.startswith("Bash") and not SAFE_BASH_RE.fullmatch(t))]
            if bad:
                add("PIPE-REVIEW-03", line, f"job {name}: the AI reviewer may use {', '.join(bad)} (only reads and PR comments allowed)")
        if has_write_token_to_contents(workflow, job):
            add("PIPE-REVIEW-03", line, f"job {name}: the AI reviewer's token has contents: write")
        prompt = str((step.get("with") or {}).get("prompt", "")) + str((step.get("with") or {}).get("claude_args", ""))
        if not re.search(r"untrusted", prompt, re.IGNORECASE):
            add("PIPE-REVIEW-03", line, f"job {name}: the AI reviewer's prompt does not treat the branch name, title and diff as untrusted data")


def has_write_token_to_contents(workflow: dict, job: dict) -> bool:
    permissions = job["permissions"] if "permissions" in job else workflow.get("permissions")
    if isinstance(permissions, dict):
        return permissions.get("contents") == "write"
    return permissions == "write-all"


def check_text(text: str, file: str = "<workflow>") -> list[Violation]:
    """Parse a workflow's text and check it; raises yaml.YAMLError / ValueError when it can't be read."""
    workflow = yaml.safe_load(text)
    if not isinstance(workflow, dict):
        raise ValueError("not a workflow mapping")
    return check_workflow(workflow, text, file)


def workflow_files(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_file():
            files.append(path)
            continue
        base = path / ".github" / "workflows"
        directory = base if base.is_dir() else path
        files += sorted(p for p in directory.glob("*") if p.suffix in (".yml", ".yaml") and p.is_file()) if directory.is_dir() else []
    return files


def run(paths: list[str], require_workflows: bool = False) -> dict:
    violations: list[Violation] = []
    errors: list[str] = []
    files = workflow_files(paths)
    for path in files:
        try:
            violations += check_text(path.read_text(encoding="utf-8"), str(path))
        except (yaml.YAMLError, ValueError, OSError, UnicodeDecodeError) as exc:
            errors.append(f"{path}: cannot read as a workflow: {str(exc).splitlines()[0] if str(exc) else type(exc).__name__}")
    if require_workflows and not files:
        errors.append(f"no workflow found under {', '.join(paths)}")
    violations.sort(key=lambda v: (v.file, v.line, v.id))
    return {"workflows": [str(p) for p in files], "violations": [asdict(v) for v in violations],
            "errors": errors, "checked": CHECKED, "not_checked_core": NOT_CHECKED_CORE}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check workflows against the core rules of docs/pipeline-baseline.md.")
    parser.add_argument("paths", nargs="*", default=["."], help="project root, workflow directory or file (default: .)")
    parser.add_argument("--require-workflows", action="store_true",
                        help="fail (exit 1) when no workflow file is found: use it in a CI gate")
    parser.add_argument("--json", action="store_true", help="print one JSON object instead of one line per violation")
    args = parser.parse_args(argv)
    result = run(args.paths, args.require_workflows)
    missing = args.require_workflows and not result["workflows"]
    if args.json:
        print(json.dumps(result, indent=2))
        return 1 if missing else 0
    for violation in result["violations"]:
        print(Violation(**violation))
    for error in result["errors"]:
        print(f"check-pipeline: {'error: ' if missing else ''}{error}", file=sys.stderr)
    if missing:
        return 1
    if not result["workflows"]:
        print("check-pipeline: no workflow files found", file=sys.stderr)
    else:
        print(f"check-pipeline: {len(result['workflows'])} workflow(s), {len(result['violations'])} violation(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
