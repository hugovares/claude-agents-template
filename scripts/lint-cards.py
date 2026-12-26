#!/usr/bin/env python3
"""Deterministic story card linter.

Implements the rules of docs/story-card-contract.md. When this script and the
contract disagree, the contract wins — fix the script.

Usage: lint-cards.py [--allow-external-deps] [--specs-dir DIR] [PATH ...]   (default: cards/)
Directories are linted recursively. For a named file, the other cards in its
directory are loaded to resolve depends_on (rules g, h, i, k), but problems are
reported only for the named files.
Exit code: 0 without errors, 1 with errors (warnings never change it).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also when loaded via importlib
try:
    from jsonschema import Draft202012Validator
    import cardlib  # noqa: E402
except ImportError as exc:  # yaml and jsonschema live only in the project venv (CONTEXT.md §5)
    sys.exit(f"lint-cards.py: missing module '{exc.name}': run with .venv/bin/python")
from cardlib import collect_files, heading_order, sections  # noqa: E402,F401  (collect_files: public API)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "story-card.schema.json"
# Contract §2: `pipeline` IDs must exist in the pipeline baseline (a table row starts with the ID).
PIPELINE_BASELINE_PATH = REPO_ROOT / "docs" / "pipeline-baseline.md"
PIPELINE_ROW_RE = re.compile(r"^\|\s*`(PIPE-[A-Z0-9]+-[0-9]{2})`\s*\|", re.MULTILINE)

# Contract §2/§11: a card's `spec` names docs/specs/<spec>.md (living specification of the capability).
SPECS_DIR = REPO_ROOT / "docs" / "specs"

# Contract §3: section order; Notes is the only optional one.
SECTIONS = ["Context", "Acceptance criteria", "Notes", "Open questions"]
OPTIONAL_SECTIONS = {"Notes"}
MIN_SCENARIOS, MAX_SCENARIOS = 2, 5
# Contract §3: banned vague terms in `Then` lines.
VAGUE_TERMS = [
    "fast", "quickly", "user-friendly", "intuitive", "nice", "properly",
    "correctly", "etc", "and so on", "should work",
]
VAGUE_RE = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in VAGUE_TERMS) + r")\b", re.IGNORECASE
)
AC_ID_RE = re.compile(r"^#\s*AC-(\d+)\s*$")
STEP_RE = re.compile(r"^(Given|When|Then|And|But)\b")


@dataclass
class Problem:
    path: Path
    rule: str
    message: str
    warning: bool = False

    def __str__(self) -> str:
        prefix = "warning: " if self.warning else ""
        return f"{self.path}:{self.rule}: {prefix}{self.message}"


@dataclass
class Card(cardlib.Card):
    """A parsed card plus its lint problems; frontmatter is None unless schema-valid."""
    problems: list[Problem] = field(default_factory=list)


def load_card(path: Path, validator: Draft202012Validator) -> Card:
    parsed = cardlib.parse_card(path)
    card = Card(path=path, frontmatter=None, body=parsed.body, parse_error=parsed.parse_error)
    if parsed.parse_error:
        card.problems.append(Problem(path, "a/schema", parsed.parse_error))
        return card
    fm = parsed.frontmatter
    schema_errors = sorted(validator.iter_errors(fm), key=lambda e: list(e.absolute_path))
    for err in schema_errors:
        where = "/".join(str(p) for p in err.absolute_path) or "(root)"
        card.problems.append(Problem(path, "a/schema", f"{where}: {err.message}"))
    # Only a schema-valid frontmatter feeds the cross-card rules.
    card.frontmatter = fm if not schema_errors else None
    return card


# ---------- per-card rules ----------

def check_filename(card: Card) -> None:  # b
    if card.id and not card.path.name.startswith(f"{card.id}-"):
        card.problems.append(Problem(
            card.path, "b/filename", f"file name must start with '{card.id}-'"))


def check_sections(card: Card) -> None:  # c
    found = heading_order(card.body)
    for name in found:
        if name not in SECTIONS:
            card.problems.append(Problem(card.path, "c/sections", f"unknown section '## {name}'"))
    for name in SECTIONS:
        if name not in OPTIONAL_SECTIONS and name not in found:
            card.problems.append(Problem(card.path, "c/sections", f"missing section '## {name}'"))
    known = [n for n in found if n in SECTIONS]
    expected = [n for n in SECTIONS if n in known]
    if known != expected or len(known) != len(set(known)):
        card.problems.append(Problem(
            card.path, "c/sections",
            f"sections out of order: found {known}, expected order {SECTIONS}"))


def parse_scenarios(card: Card) -> list[dict]:
    """Scenarios inside '## Acceptance criteria': {'ac': int|None, 'name': str, 'steps': [...]}"""
    lines = sections(card.body).get("Acceptance criteria", [])
    scenarios: list[dict] = []
    pending_ac: int | None = None
    for raw in lines:
        line = raw.strip()
        m = AC_ID_RE.match(line)
        if m:
            pending_ac = int(m.group(1))
            continue
        if line.startswith("Scenario:"):
            scenarios.append({"ac": pending_ac, "name": line[len("Scenario:"):].strip(), "steps": []})
            pending_ac = None
            continue
        if scenarios and STEP_RE.match(line):
            scenarios[-1]["steps"].append(line)
    return scenarios


def scenario_label(sc: dict, index: int) -> str:
    return f"AC-{sc['ac']}" if sc["ac"] is not None else f"scenario #{index + 1} '{sc['name']}'"


def check_scenario_ids(card: Card, scenarios: list[dict]) -> None:  # d
    rule = "d/scenarios"
    count = len(scenarios)
    if not MIN_SCENARIOS <= count <= MAX_SCENARIOS:
        card.problems.append(Problem(
            card.path, rule, f"{count} scenarios; the contract requires {MIN_SCENARIOS} to {MAX_SCENARIOS}"))
    for i, sc in enumerate(scenarios):
        if sc["ac"] is None:
            card.problems.append(Problem(
                card.path, rule, f"scenario #{i + 1} '{sc['name']}' has no '# AC-N' id line"))
    ids = [sc["ac"] for sc in scenarios if sc["ac"] is not None]
    dupes = sorted({n for n in ids if ids.count(n) > 1})
    for n in dupes:
        card.problems.append(Problem(card.path, rule, f"duplicate scenario id AC-{n}"))
    if ids and not dupes and ids != list(range(1, len(ids) + 1)):
        found = ", ".join(f"AC-{n}" for n in ids)
        card.problems.append(Problem(
            card.path, rule, f"scenario ids must be sequential from AC-1: found {found}"))


def check_steps(card: Card, scenarios: list[dict]) -> None:  # e
    for i, sc in enumerate(scenarios):
        keywords = {step.split()[0] for step in sc["steps"]}
        missing = [k for k in ("Given", "When", "Then") if k not in keywords]
        if missing:
            card.problems.append(Problem(
                card.path, "e/steps", f"{scenario_label(sc, i)} has no {'/'.join(missing)} step"))


def check_vague_terms(card: Card, scenarios: list[dict]) -> None:  # f
    for i, sc in enumerate(scenarios):
        in_then = False
        for step in sc["steps"]:
            keyword = step.split()[0]
            if keyword == "Then":
                in_then = True
            elif keyword in ("Given", "When"):
                in_then = False
            if in_then and keyword in ("Then", "And"):
                for m in VAGUE_RE.finditer(step):
                    card.problems.append(Problem(
                        card.path, "f/vague-term",
                        f"{scenario_label(sc, i)}: vague term '{m.group(1)}' in \"{step}\""))


def check_open_questions(card: Card) -> None:  # j
    fm = card.frontmatter
    if not fm or fm.get("status") != "in_progress":
        return
    open_items = card.open_questions()
    if open_items:
        card.problems.append(Problem(
            card.path, "j/open-questions",
            f"status is in_progress but {len(open_items)} open question(s) remain: {open_items[0]}"))


def baseline_pipeline_ids() -> set[str] | None:
    """IDs defined in docs/pipeline-baseline.md; None when the file is missing."""
    if not PIPELINE_BASELINE_PATH.is_file():
        return None
    return set(PIPELINE_ROW_RE.findall(PIPELINE_BASELINE_PATH.read_text(encoding="utf-8")))


def check_pipeline_ids(card: Card, known: set[str] | None) -> None:  # l
    fm = card.frontmatter
    if not fm or not fm.get("pipeline"):
        return
    if known is None:
        card.problems.append(Problem(
            card.path, "l/pipeline-id", "pipeline is set but docs/pipeline-baseline.md does not exist"))
        return
    for pipe_id in fm["pipeline"]:
        if pipe_id not in known:
            card.problems.append(Problem(
                card.path, "l/pipeline-id", f"{pipe_id} is not defined in docs/pipeline-baseline.md"))


def check_spec(card: Card, specs_dir: Path) -> None:  # m
    """Contract §2: the spec file exists once the card left `todo`; a `done` card's spec names it."""
    fm = card.frontmatter
    if not fm or not fm.get("spec") or fm.get("status") == "todo":
        return
    spec_path = specs_dir / f"{fm['spec']}.md"
    if not spec_path.is_file():
        card.problems.append(Problem(
            card.path, "m/spec", f"status is {fm['status']} but spec file {spec_path} does not exist: "
                                 "create it from docs/specs/TEMPLATE.md"))
    elif fm["status"] == "done" and fm["id"] not in spec_path.read_text(encoding="utf-8"):
        card.problems.append(Problem(
            card.path, "m/spec", f"status is done but {spec_path} does not mention {fm['id']}"))


# ---------- cross-card rules ----------

def check_duplicate_ids(cards: list[Card]) -> list[Problem]:  # i
    first: dict[str, Card] = {}
    problems = []
    for card in cards:
        if not card.id:
            continue
        if card.id in first:
            problems.append(Problem(
                card.path, "i/duplicate-id", f"id {card.id} is already used by {first[card.id].path}"))
        else:
            first[card.id] = card
    return problems


def check_missing_deps(by_id: dict[str, Card], allow_external: bool) -> list[Problem]:  # g
    problems = []
    for card in by_id.values():
        for dep, dep_status in cardlib.dependency_states(card, by_id):
            if dep_status is None:
                msg = f"depends_on {dep}, which is not in the analyzed set"
                problems.append(Problem(card.path, "g/missing-dep", msg, warning=allow_external))
    return problems


def check_cycles(by_id: dict[str, Card], targets: set[Path]) -> list[Problem]:  # h
    WHITE, GREY, BLACK = 0, 1, 2
    color = {cid: WHITE for cid in by_id}
    problems: list[Problem] = []
    stack: list[str] = []

    def visit(cid: str) -> None:
        color[cid] = GREY
        stack.append(cid)
        for dep in by_id[cid].depends_on:
            if dep not in by_id:
                continue
            if color[dep] == GREY:
                cycle = stack[stack.index(dep):] + [dep]
                # Attribute the cycle to a requested card, so filtering keeps it.
                owner = next((by_id[c].path for c in cycle if by_id[c].path in targets), by_id[dep].path)
                problems.append(Problem(
                    owner, "h/cycle", "dependency cycle: " + " -> ".join(cycle)))
            elif color[dep] == WHITE:
                visit(dep)
        stack.pop()
        color[cid] = BLACK

    for cid in sorted(by_id):
        if color[cid] == WHITE:
            visit(cid)
    return problems


def check_dep_status(by_id: dict[str, Card]) -> list[Problem]:  # k
    problems = []
    for card in by_id.values():
        status = card.status
        if status not in ("in_progress", "done"):
            continue
        for dep, dep_status in cardlib.dependency_states(card, by_id):
            if dep_status is None:
                continue  # rule g's concern
            if dep_status != "done":
                problems.append(Problem(
                    card.path, "k/dep-status",
                    f"status is {status} but dependency {dep} is {dep_status}",
                    warning=(status == "done")))
    return problems


# ---------- driver ----------

def context_files(paths: list[str], targets: list[Path]) -> list[Path]:
    """Cards next to explicitly named files: used to resolve depends_on, never reported on."""
    wanted = {t.resolve() for t in targets}
    context: list[Path] = []
    for p in map(Path, paths):
        if p.is_file():
            for sibling in sorted(p.parent.glob("*.md")):
                if sibling.resolve() not in wanted and sibling not in context:
                    context.append(sibling)
    return context


def lint(files: list[Path], allow_external_deps: bool = False,
         context: list[Path] | None = None, specs_dir: Path | None = None) -> list[Problem]:
    """Lint `files`; `context` cards only feed the cross-card rules (g, h, i, k)."""
    validator = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    targets = set(files)
    # Context first: a duplicate id is reported on the later card, i.e. the requested one.
    cards = [load_card(f, validator) for f in [*(context or []), *files]]
    known_pipeline_ids = baseline_pipeline_ids()
    specs_dir = specs_dir if specs_dir is not None else SPECS_DIR
    for card in cards:
        check_filename(card)
        check_sections(card)
        scenarios = parse_scenarios(card)
        check_scenario_ids(card, scenarios)
        check_steps(card, scenarios)
        check_vague_terms(card, scenarios)
        check_open_questions(card)
        check_pipeline_ids(card, known_pipeline_ids)
        check_spec(card, specs_dir)
    problems = [p for card in cards for p in card.problems]
    problems += check_duplicate_ids(cards)
    by_id = cardlib.index_by_id(cards)
    problems += check_missing_deps(by_id, allow_external_deps)
    problems += check_cycles(by_id, targets)
    problems += check_dep_status(by_id)
    return [p for p in problems if p.path in targets]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint story cards against docs/story-card-contract.md.")
    parser.add_argument("paths", nargs="*", default=["cards"], help="card files or directories (default: cards/)")
    parser.add_argument("--allow-external-deps", action="store_true",
                        help="report depends_on ids outside the analyzed set as warnings, not errors")
    parser.add_argument("--specs-dir", type=Path, default=None,
                        help="folder with the living specs (default: docs/specs/ next to scripts/)")
    args = parser.parse_args(argv)
    try:
        files = collect_files(args.paths)
    except FileNotFoundError as exc:
        parser.error(f"path not found: {exc}")
    problems = lint(files, args.allow_external_deps, context_files(args.paths, files), args.specs_dir)
    for problem in problems:
        print(problem)
    errors = sum(not p.warning for p in problems)
    warnings = len(problems) - errors
    print(f"{len(files)} cards, {errors} errors, {warnings} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
