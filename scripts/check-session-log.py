#!/usr/bin/env python3
"""Validate SESSION_LOG.md entries against the format of SESSION_LOG.md.template.

Two modes:

  --session   Only the latest entry; run by the /orchestrate session at the end, before the end
              checkpoint. The session never fills a human-only field, so here:
                - `post_delivery_fixes`, `review_escaped` and every `Human proof:` value are
                  exactly `human:`;
                - outcome `pending-platform-proof` has at least one `Human proof: AC-n — human:`;
                - the `Metrics:` block is present with every field the entry's design has
                  (the template's list; the four `review_*` fields exist from design
                  orchestration-skill-v3 on and are left out when the card never reached the
                  code review, but all four are there once one is; `tdd` exists from design
                  orchestration-skill-v4 on and is `red-proven`, `exempt` or `missing`), none of
                  them empty.
              Fails with a message saying how to fix the entry; the session fixes it and re-runs.
  default     Every entry, format only (safe for CI, never fails on what a human filled in later):
                - every `Human proof:` is `AC-<n> — <value>` and every `Human decision:` is not empty;
                - `post_delivery_fixes` and `review_escaped`, when present, are `human:` or a value;
                  an entry of design orchestration-skill-v3 or later must have them
                  (`review_escaped` only when it has review_* fields at all); older designs
                  (and an entry that names no design) predate the fields: checked leniently.

Usage: check-session-log.py [--session] [SESSION_LOG]   (default: SESSION_LOG.md)
Output: one line per problem, `file:line: <entry heading>: problem`.
Exit code: 0 clean, 1 problems found, 2 the log is missing or an option is unknown.
Needs only the standard library (runs with the system python3).
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HUMAN = "human:"
# Designs from before the code-review gate: no review_* fields. Any other name (the current
# design, or an experiment's own) is checked in full.
LEGACY_DESIGNS = {"orchestrator-subagent", "orchestration-skill", "orchestration-skill-v2"}
# Designs from before the test-first red step: no `tdd` field (entries stay valid as written).
PRE_TDD_DESIGNS = LEGACY_DESIGNS | {"orchestration-skill-v3"}
TDD_VALUES = {"red-proven", "exempt", "missing"}
BASE_FIELDS = ["card", "design", "outcome", "acceptance", "qa_rejections", "human_interventions",
               "post_delivery_fixes", "agents", "session_total"]
REVIEW_FIELDS = ["review_rounds", "review_findings", "review_fixed", "review_escaped"]
HUMAN_FIELDS = ["post_delivery_fixes", "review_escaped"]
MAY_BE_UNMEASURED = {"agents", "session_total"}  # `?` is allowed inside, `human:` is not needed

HEADING_RE = re.compile(r"^## (.*)$")
METRICS_RE = re.compile(r"^-\s+Metrics:\s*$")
FIELD_RE = re.compile(r"^ {2}-\s+([A-Za-z_]+):\s*(.*)$")
TOP_RE = re.compile(r"^-\s+(Human proof|Human decision):\s*(.*)$")
PROOF_RE = re.compile(r"^(AC-\d+\b[^—]*?)\s+—\s+(\S.*)$")


@dataclass
class Entry:
    heading: str
    line: int
    proofs: list[tuple[int, str]] = field(default_factory=list)      # (line, text after the colon)
    decisions: list[tuple[int, str]] = field(default_factory=list)
    metrics_line: int | None = None
    metrics: dict[str, tuple[int, str]] = field(default_factory=dict)  # name -> (line, value)

    @property
    def design(self) -> str:
        value = self.metrics.get("design", (0, ""))[1]
        return value.split()[0] if value.split() else ""

    @property
    def pre_tdd(self) -> bool:
        return self.design in PRE_TDD_DESIGNS

    @property
    def legacy(self) -> bool:
        return self.design in LEGACY_DESIGNS


def parse(text: str) -> list[Entry]:
    """Entries (`## ` headings outside code fences) with their Human lines and Metrics fields."""
    entries: list[Entry] = []
    in_fence = in_metrics = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        heading = HEADING_RE.match(line)
        if heading:
            entries.append(Entry(heading.group(1).strip(), number))
            in_metrics = False
            continue
        if not entries:
            continue
        entry = entries[-1]
        if METRICS_RE.match(line):
            entry.metrics_line, in_metrics = number, True
            continue
        top = TOP_RE.match(line)
        if top:
            in_metrics = False
            (entry.proofs if top.group(1) == "Human proof" else entry.decisions).append((number, top.group(2).strip()))
            continue
        if in_metrics:
            item = FIELD_RE.match(line)
            if item:
                entry.metrics[item.group(1)] = (number, item.group(2).strip())
            elif line.strip() and not line.startswith("  "):
                in_metrics = False
    return entries


def proof_value(text: str) -> str | None:
    """The value of a `Human proof:` line (`AC-<n> — <value>`), or None when malformed."""
    match = PROOF_RE.match(text)
    return match.group(2).strip() if match else None


def check_format(entry: Entry, problems: list[tuple[int, str]]) -> None:
    for number, text in entry.proofs:
        if proof_value(text) is None:
            problems.append((number, "Human proof: must read `AC-<n> — <where and evidence>`, "
                                     "or `AC-<n> — human:` until the human proves it"))
    for number, text in entry.decisions:
        if not text:
            problems.append((number, "Human decision: is empty (`<what was decided> — <why>`)"))
    for name in HUMAN_FIELDS:
        if name in entry.metrics and not entry.metrics[name][1]:
            problems.append((entry.metrics[name][0], f"{name} is empty: write `human:` or the value"))
    if "tdd" in entry.metrics and entry.metrics["tdd"][1] not in TDD_VALUES:
        problems.append((entry.metrics["tdd"][0], f"tdd is `{entry.metrics['tdd'][1][:30]}`: "
                                                  f"use one of {', '.join(sorted(TDD_VALUES))}"))
    # An entry with no design cannot be placed (a stub from a stopped session): lenient like old ones.
    if not entry.legacy and entry.design and entry.metrics_line is not None:
        review_started = any(name in entry.metrics for name in REVIEW_FIELDS)
        for name in HUMAN_FIELDS:
            if name not in entry.metrics and (name != "review_escaped" or review_started):
                problems.append((entry.metrics_line, f"{name} is missing: write `{name}: human:`"))


def check_session(entry: Entry, problems: list[tuple[int, str]]) -> None:
    for number, text in entry.proofs:
        value = proof_value(text)
        if value is not None and value != HUMAN:
            problems.append((number, f"Human proof value is `{value[:40]}`: the session writes "
                                     f"`Human proof: AC-<n> — human:` and never anything else; the human fills it in"))
    pending = entry.metrics.get("outcome", (0, ""))[1] == "pending-platform-proof"
    if pending and not any(proof_value(t) == HUMAN for _, t in entry.proofs):
        problems.append((entry.metrics["outcome"][0],
                         "outcome pending-platform-proof needs a `Human proof: AC-<n> — human:` line per "
                         "pending criterion (before `Metrics:`)"))
    if entry.metrics_line is None:
        problems.append((entry.line, "no `Metrics:` block: add it as in SESSION_LOG.md.template"))
        return
    # delivery.md: a card that never reached the code review (path C, an early stop) leaves the four
    # review_* fields out; once one is written, all four are.
    review_started = any(name in entry.metrics for name in REVIEW_FIELDS)
    required = BASE_FIELDS + (REVIEW_FIELDS if review_started else []) + ([] if entry.pre_tdd else ["tdd"])
    for name in required:
        if name not in entry.metrics:
            problems.append((entry.metrics_line, f"metrics field {name} is missing"))
        elif not entry.metrics[name][1] and name != "agents":  # agents' value sits in its sub-lines
            problems.append((entry.metrics[name][0], f"metrics field {name} is empty"))
    for name in HUMAN_FIELDS:
        if name in entry.metrics and entry.metrics[name][1] not in ("", HUMAN):
            problems.append((entry.metrics[name][0], f"{name} is `{entry.metrics[name][1][:30]}`: it is "
                                                     f"human-only, write `{name}: human:`"))


def run(text: str, path: str, session: bool) -> list[str]:
    entries = parse(text)
    targets = entries[-1:] if session else entries
    out: list[str] = []
    for entry in targets:
        problems: list[tuple[int, str]] = []
        check_format(entry, problems)
        if session:
            check_session(entry, problems)
        seen = set()
        for number, message in sorted(problems):
            if (number, message) not in seen:
                seen.add((number, message))
                out.append(f"{path}:{number}: {entry.heading}: {message}")
    if session and not entries:
        out.append(f"{path}:1: no entry found: append this session's entry first")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate SESSION_LOG.md entries.")
    parser.add_argument("log", nargs="?", default="SESSION_LOG.md", help="session log (default: SESSION_LOG.md)")
    parser.add_argument("--session", action="store_true", help="latest entry only, strict: human fields must be `human:`")
    args = parser.parse_args(argv)
    path = Path(args.log)
    if not path.is_file():
        print(f"{path}: no such file", file=sys.stderr)
        return 2
    problems = run(path.read_text(encoding="utf-8"), str(path), args.session)
    for problem in problems:
        print(problem)
    if problems:
        print(f"check-session-log: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
