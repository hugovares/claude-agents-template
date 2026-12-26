#!/usr/bin/env python3
"""Session metrics: one row per SESSION_LOG.md entry, one column per metric.

Reads the `- Metrics:` block of each entry (format and rules in
SESSION_LOG.md.template, CLAUDE.md §10) so runs of the same card under
different designs can be compared. The `date` column keeps the heading's
time as written: `YYYY-MM-DD HH:MM -03:00` (local time with UTC offset), or
`YYYY-MM-DD HH:MM` in older entries. Values are printed as written: `human:`
and `?` (not measured yet) stay literal; an entry without the block, or
without a field, gets empty cells. Values in `agents` and `session_total` are
kept whole, in any of the formats session-tokens.py has printed: the current
`agents` line `model=<model> tokens=<total> (in=<n> cc=<n> cr=<n> out=<n>) duration=...`,
the same without `model=`, or the older `tokens=<n>|? duration=...`; a log
may mix them. The code-review fields (`review_rounds`, `review_findings` as `blocker=<n> major=<n> minor=<n> doubt=<n>`,
`review_fixed`, `review_escaped`) are printed as written; entries from before the gate lack them and get empty cells.
So does `tdd` (`red-proven`, `exempt` or `missing`, from design `orchestration-skill-v4` on).
`design` is kept as written, e.g. `orchestration-skill-v3 (session: <model>)`.
No validation, with one warning on stderr:
an entry with `outcome: done` but no `acceptance` (empty or `?`) means no
product-qa-reviewer verdict was recorded, so it should be `done-unreviewed`.
The output itself is unchanged.

Usage: session-metrics.py [SESSION_LOG] [--csv]   (default: SESSION_LOG.md)
Exit code: 0 (warnings included), or 1 when the log file does not exist.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also when loaded via importlib
try:
    import cardlib  # noqa: E402
except ImportError as exc:  # yaml lives only in the project venv (CONTEXT.md §5)
    sys.exit(f"session-metrics.py: missing module '{exc.name}': run with .venv/bin/python")

FIELDS = ["card", "design", "outcome", "acceptance", "qa_rejections", "human_interventions",
          "post_delivery_fixes", "review_rounds", "review_findings", "review_fixed", "review_escaped",
          "tdd", "agents", "session_total"]
COLUMNS = ["date", "topic", *FIELDS]

HEADING_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}(?: [+-]\d{2}:\d{2})?)\s+—\s+(.*)$")
METRICS_RE = re.compile(r"^-\s+Metrics:\s*$")
ITEM_RE = re.compile(r"^( +)-\s+([^:]+):\s*(.*)$")


def split_entries(text: str) -> list[tuple[str, list[str]]]:
    """(heading text, its lines) per `## ` heading outside code fences."""
    entries: list[tuple[str, list[str]]] = []
    for line, in_fence in cardlib.body_lines_outside_fences(text):
        if not in_fence and line.startswith("## "):
            entries.append((line[3:].strip(), []))
        elif entries:
            entries[-1][1].append(line)
    return entries


def parse_metrics(lines: list[str]) -> dict[str, str]:
    """Fields of the entry's `- Metrics:` block; `agents` joined as 'name values; ...'."""
    values: dict[str, str] = {}
    agents: list[str] = []
    in_block, current = False, None
    for line in lines:
        if not in_block:
            in_block = bool(METRICS_RE.match(line))
            continue
        if not line.strip():
            continue
        item = ITEM_RE.match(line)
        if not item:
            break  # a non-indented line ends the block
        indent, key, value = len(item.group(1)), item.group(2).strip(), item.group(3).strip()
        if indent >= 4 and current == "agents":
            agents.append(f"{key} {value}".strip())
        elif indent < 4:
            current = key
            if key in FIELDS and key != "agents":
                values[key] = value
    if agents:
        values["agents"] = "; ".join(agents)
    return values


def rows(text: str) -> list[dict[str, str]]:
    result = []
    for heading, lines in split_entries(text):
        match = HEADING_RE.match(heading)
        date, topic = (match.group(1), match.group(2).strip()) if match else ("", heading)
        metrics = parse_metrics(lines)
        result.append({"date": date, "topic": topic, **{f: metrics.get(f, "") for f in FIELDS}})
    return result


def table(data: list[dict[str, str]]) -> str:
    widths = {c: max([len(c), *(len(r[c]) for r in data)]) for c in COLUMNS}
    def line(cells: dict[str, str]) -> str:
        return "  ".join(cells[c].ljust(widths[c]) for c in COLUMNS).rstrip()
    out = [line({c: c for c in COLUMNS}), line({c: "-" * widths[c] for c in COLUMNS})]
    out += [line(r) for r in data]
    return "\n".join(out) + "\n"


def unreviewed_done_warnings(data: list[dict[str, str]]) -> list[str]:
    """Entries marked `done` with no QA acceptance recorded: they should read `done-unreviewed`."""
    return [f"warning: entry '{r['date'] or r['topic']}' has outcome: done but no acceptance "
            f"(no product-qa-reviewer verdict recorded) — use outcome: done-unreviewed"
            for r in data if r["outcome"] == "done" and r["acceptance"] in ("", "?")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the Metrics block of each SESSION_LOG.md entry.")
    parser.add_argument("log", nargs="?", default="SESSION_LOG.md", help="session log (default: SESSION_LOG.md)")
    parser.add_argument("--csv", action="store_true", help="print CSV instead of a table")
    args = parser.parse_args(argv)
    path = Path(args.log)
    if not path.is_file():
        print(f"{path}: no such file", file=sys.stderr)
        return 1
    data = rows(path.read_text(encoding="utf-8"))
    for warning in unreviewed_done_warnings(data):
        print(warning, file=sys.stderr)
    if args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    else:
        sys.stdout.write(table(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
