#!/usr/bin/env python3
"""Token usage of a Claude Code session and its subagents, read from the transcripts.

Measured, never estimated: every number is a sum of the `message.usage` fields Claude Code
writes to the session transcripts (format observed in Claude Code 2.1.x; the docs give the
transcript location, `transcript_path`, but not its usage fields):

  <projects>/<project>/<session-id>.jsonl                          the session
  <projects>/<project>/<session-id>/subagents/agent-<id>.jsonl     each subagent it ran
  <projects>/<project>/<session-id>/subagents/agent-<id>.meta.json its agentType

`<projects>` is `$CLAUDE_CONFIG_DIR/projects`, else `~/.claude/projects`. One API call is
written as several `assistant` lines (one per content block) carrying the same usage, so
calls are counted once per `message.id`.

Per call: `input_tokens` (in), `cache_creation_input_tokens` (cc), `cache_read_input_tokens`
(cr), `output_tokens` (out). total = in + cc + cr + out — everything the API processed.
Cache reads usually dominate and are billed far below input, so always read the total with
its parts (SESSION_LOG.md.template, "tokens=").

The session's own line counts only its transcript; `session_total` is the session plus every
subagent. The transcript is written asynchronously: calls made after this script runs (e.g.
writing the log entry itself) are not counted.

Models come from the same `assistant` lines: `message.model` (observed in real transcripts).
`<synthetic>` (messages Claude Code writes itself, no API call) is skipped; several models
(a /model switch, or runs of one agent type on different models) are joined with `+` in
order of first appearance; none found → `?`. The `design` line names the setup under test:
DESIGN below is the single place the current design's identifier is defined, and `--design`
overrides it for an experiment. The session's model is the main transcript's only.

Usage: session-tokens.py [--session ID | --transcript PATH] [--log] [--design NAME]
  --session ID       session id (default: $CLAUDE_CODE_SESSION_ID, set inside Claude Code)
  --transcript PATH  the session's .jsonl, instead of looking it up by id
  --log              print SESSION_LOG.md Metrics lines (design, agents, session_total)
  --design NAME      design identifier for the `design` line (default: DESIGN)
Exit code: 0, or 1 when the session transcript can't be found (nothing is estimated).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

DESIGN = "orchestration-skill-v2"  # the current design under test; change it only here

PARTS = (("in", "input_tokens"), ("cc", "cache_creation_input_tokens"),
         ("cr", "cache_read_input_tokens"), ("out", "output_tokens"))
SYNTHETIC_MODEL = "<synthetic>"


@dataclass
class Usage:
    calls: int = 0
    parts: dict[str, int] = field(default_factory=lambda: {short: 0 for short, _ in PARTS})
    models: list[str] = field(default_factory=list)  # distinct, in order of first appearance

    @property
    def total(self) -> int:
        return sum(self.parts.values())

    def add(self, other: "Usage") -> None:
        self.calls += other.calls
        for short in self.parts:
            self.parts[short] += other.parts[short]
        self.models += [m for m in other.models if m not in self.models]

    def model_value(self) -> str:
        return "+".join(self.models) or "?"

    def log_value(self) -> str:
        p = self.parts
        return f"tokens={self.total} (in={p['in']} cc={p['cc']} cr={p['cr']} out={p['out']})"


@dataclass
class Transcript:
    label: str
    path: Path
    usage: Usage


def read_usage(path: Path) -> Usage:
    """Sum of usage over the distinct API calls (message.id) of one transcript, and its models."""
    seen: dict[str, dict] = {}
    anonymous: list[dict] = []
    models: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue  # a line cut by a concurrent write: skip it, never guess it
            message = entry.get("message") if isinstance(entry, dict) else None
            if entry.get("type") != "assistant" or not isinstance(message, dict):
                continue
            model = message.get("model")
            if isinstance(model, str) and model and model != SYNTHETIC_MODEL and model not in models:
                models.append(model)
            usage = message.get("usage")
            if not isinstance(usage, dict):
                continue
            key = message.get("id") or entry.get("requestId")
            if key:
                seen[key] = usage
            else:
                anonymous.append(usage)
    result = Usage(models=models)
    for usage in [*seen.values(), *anonymous]:
        result.calls += 1
        for short, name in PARTS:
            value = usage.get(name)
            result.parts[short] += value if isinstance(value, int) else 0
    return result


def agent_label(transcript: Path) -> str:
    meta = transcript.with_name(transcript.name[: -len(".jsonl")] + ".meta.json")
    try:
        agent_type = json.loads(meta.read_text(encoding="utf-8")).get("agentType")
    except (OSError, json.JSONDecodeError, AttributeError):
        agent_type = None
    return agent_type or "unknown-agent"


def projects_dir() -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(config) / "projects" if config else Path.home() / ".claude" / "projects"


def find_transcript(session: str, root: Path) -> Path:
    matches = sorted(root.glob(f"*/{session}.jsonl"))
    if not matches:
        raise LookupError(f"no transcript {session}.jsonl under {root}")
    if len(matches) > 1:
        raise LookupError(f"session {session} found in several projects: " + ", ".join(map(str, matches)))
    return matches[0]


def collect(session_file: Path) -> list[Transcript]:
    """The session first, then its subagents in file-name order."""
    items = [Transcript("session", session_file, read_usage(session_file))]
    subagents = session_file.with_suffix("") / "subagents"
    for path in sorted(subagents.glob("agent-*.jsonl")):
        items.append(Transcript(agent_label(path), path, read_usage(path)))
    return items


def table(items: list[Transcript], total: Usage) -> str:
    header = ["transcript", "calls", "in", "cc", "cr", "out", "total"]
    rows = [[t.label if t.label == "session" else f"{t.label} ({t.path.stem})", str(t.usage.calls),
             *(str(t.usage.parts[s]) for s, _ in PARTS), str(t.usage.total)] for t in items]
    rows.append(["session_total", str(total.calls), *(str(total.parts[s]) for s, _ in PARTS), str(total.total)])
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    def line(cells: list[str]) -> str:
        return "  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(cells, widths)))
    return "\n".join([line(header), line(["-" * w for w in widths]), *map(line, rows)]) + "\n"


def log_lines(items: list[Transcript], total: Usage, design: str = DESIGN) -> str:
    """Metrics lines: design (with the session's own model), one `agents` line per agent type
    (its runs summed, with their models), session_total. Append duration= to the last two."""
    by_type: dict[str, Usage] = {}
    for item in items[1:]:
        by_type.setdefault(item.label, Usage()).add(item.usage)
    lines = [f"  - design: {design} (session: {items[0].usage.model_value()})"]
    if by_type:
        lines.append("  - agents:")
        lines += [f"    - {name}: model={usage.model_value()} {usage.log_value()}"
                  for name, usage in by_type.items()]
    else:
        lines.append("  - agents: none")
    lines.append(f"  - session_total: {total.log_value()}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Token usage of a Claude Code session and its subagents.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--session", help="session id (default: $CLAUDE_CODE_SESSION_ID)")
    source.add_argument("--transcript", type=Path, help="path to the session's .jsonl transcript")
    parser.add_argument("--log", action="store_true", help="print SESSION_LOG.md Metrics lines")
    parser.add_argument("--design", default=DESIGN, help=f"design identifier (default: {DESIGN})")
    args = parser.parse_args(argv)
    if not args.design.strip():
        parser.error("--design must not be empty")

    if args.transcript:
        session_file = args.transcript
        if not session_file.is_file():
            print(f"session-tokens: {session_file}: no such file", file=sys.stderr)
            return 1
    else:
        session = args.session or os.environ.get("CLAUDE_CODE_SESSION_ID")
        if not session:
            print("session-tokens: no session: pass --session ID or --transcript PATH "
                  "(CLAUDE_CODE_SESSION_ID is not set)", file=sys.stderr)
            return 1
        try:
            session_file = find_transcript(session, projects_dir())
        except LookupError as error:
            print(f"session-tokens: {error}", file=sys.stderr)
            return 1

    items = collect(session_file)
    total = Usage()
    for item in items:
        total.add(item.usage)
    sys.stdout.write(log_lines(items, total, args.design.strip()) if args.log else table(items, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
