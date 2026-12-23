"""Shared story card reading for scripts/lint-cards.py and scripts/cards-status.py.

Parses a card file (frontmatter, body sections, open questions) and resolves
depends_on against a set of cards. No validation here: the contract rules live
in lint-cards.py. Format: docs/story-card-contract.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

CHECKED_ITEM_RE = re.compile(r"^-\s\[[xX]\]")


def split_frontmatter(text: str) -> tuple[str | None, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
    return None, text


def body_lines_outside_fences(body: str) -> list[tuple[str, bool]]:
    """Return (line, in_fence) pairs; fence delimiter lines count as in_fence."""
    out, in_fence = [], False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            out.append((line, True))
            in_fence = not in_fence
            continue
        out.append((line, in_fence))
    return out


def sections(body: str) -> dict[str, list[str]]:
    """Map each `## ` heading (outside code fences) to its lines, in order."""
    result: dict[str, list[str]] = {}
    current = None
    for line, in_fence in body_lines_outside_fences(body):
        if not in_fence and line.startswith("## "):
            current = line[3:].strip()
            result.setdefault(current, [])
            continue
        if current is not None:
            result[current].append(line)
    return result


def heading_order(body: str) -> list[str]:
    return [
        line[3:].strip()
        for line, in_fence in body_lines_outside_fences(body)
        if not in_fence and line.startswith("## ")
    ]


@dataclass
class Card:
    path: Path
    frontmatter: dict | None
    body: str
    parse_error: str | None = None

    @property
    def id(self) -> str | None:
        fm = self.frontmatter
        return fm.get("id") if isinstance(fm, dict) and isinstance(fm.get("id"), str) else None

    @property
    def status(self) -> str | None:
        return self.frontmatter.get("status") if self.frontmatter else None

    @property
    def depends_on(self) -> list[str]:
        deps = self.frontmatter.get("depends_on") if self.frontmatter else None
        return list(deps) if isinstance(deps, list) else []

    def open_questions(self) -> list[str]:
        """Open lines under `## Open questions`, stripped.

        Strict rule (docs/story-card-contract.md §3): every non-empty line that is not a
        checked `- [x]` / `- [X]` item is open. No exceptions: an HTML comment or a
        placeholder counts, and so does a continuation line under a checked item, so write
        each checked item on one line.
        """
        stripped = (line.strip() for line in sections(self.body).get("Open questions", []))
        return [line for line in stripped if line and not CHECKED_ITEM_RE.match(line)]


def parse_card(path: Path) -> Card:
    """Read a card; on failure, `frontmatter` is None and `parse_error` says why."""
    raw_fm, body = split_frontmatter(path.read_text(encoding="utf-8"))
    if raw_fm is None:
        return Card(path, None, body, "missing YAML frontmatter delimited by '---'")
    try:
        fm = yaml.safe_load(raw_fm)
    except yaml.YAMLError as exc:
        return Card(path, None, body, f"frontmatter is not valid YAML: {exc}")
    if not isinstance(fm, dict):
        return Card(path, None, body, "frontmatter must be a YAML mapping")
    return Card(path, fm, body)


def collect_files(paths: list[str]) -> list[Path]:
    """Expand directories recursively to their *.md files; raise for a missing path."""
    files: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            files.extend(sorted(p.rglob("*.md")))
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(str(p))
    return files


def index_by_id(cards: list[Card]) -> dict[str, Card]:
    """Cards with a frontmatter, by id; on duplicates the first one wins."""
    by_id: dict[str, Card] = {}
    for card in cards:
        if card.frontmatter and card.id not in by_id:
            by_id[card.id] = card
    return by_id


def dependency_states(card: Card, by_id: dict[str, Card]) -> list[tuple[str, str | None]]:
    """(dependency id, its status) per depends_on entry; status is None if the id is unknown."""
    return [(dep, by_id[dep].status if dep in by_id else None) for dep in card.depends_on]


def read_cards(directory: Path, required_fields: tuple[str, ...] = ("id", "status", "release")
               ) -> tuple[list[Card], list[str]]:
    """Return (readable cards, 'path: unreadable: reason' lines) for every card under directory."""
    cards, unreadable = [], []
    for path in collect_files([str(directory)]):
        card = parse_card(path)
        reason = card.parse_error
        if not reason:
            missing = [f for f in required_fields if not isinstance(card.frontmatter.get(f), str)]
            reason = f"missing or non-string field(s): {', '.join(missing)}" if missing else None
        if reason:
            unreadable.append(f"{path}: unreadable: {reason.splitlines()[0]}")
        else:
            cards.append(card)
    return cards, unreadable


def not_ready_reasons(card: Card, by_id: dict[str, Card]) -> list[str]:
    """Why a card cannot start now; empty means ready (for a todo card). Contract §8."""
    reasons = []
    if card.status == "blocked":
        reasons.append("status is blocked (reason in SESSION_LOG.md)")
    for dep, dep_status in dependency_states(card, by_id):
        if dep_status is None:
            reasons.append(f"dependency {dep} does not exist")
        elif dep_status != "done":
            reasons.append(f"dependency {dep} is {dep_status}")
    questions = len(card.open_questions())
    if questions:
        reasons.append(f"{questions} open question{'s' if questions > 1 else ''}")
    return reasons
