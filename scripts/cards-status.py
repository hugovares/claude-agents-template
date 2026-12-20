#!/usr/bin/env python3
"""Story card board: cards by release and status, then what is ready to start.

A card is ready to start when its status is todo, it has no unchecked `- [ ]`
open questions, and every depends_on card is done (docs/story-card-contract.md
§8). Status comes only from each card's frontmatter. This script reads cards;
it does not validate them — run lint-cards.py for that.

Usage: cards-status.py [DIRECTORY]   (default: cards/)
Exit code: 0 when every card could be read, 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also when loaded via importlib
import cardlib  # noqa: E402

# Contract §6 and §2 orders.
RELEASES = ["R0", "R1", "R2", "R3", "R4", "R5"]
STATUSES = ["todo", "in_progress", "done", "blocked"]
REQUIRED_FIELDS = ("id", "status", "release")


def read_cards(directory: Path) -> tuple[list[cardlib.Card], list[str]]:
    """Return (readable cards, 'path: unreadable: reason' lines)."""
    cards, unreadable = [], []
    for path in cardlib.collect_files([str(directory)]):
        card = cardlib.parse_card(path)
        reason = card.parse_error
        if not reason:
            missing = [f for f in REQUIRED_FIELDS if not isinstance(card.frontmatter.get(f), str)]
            reason = f"missing or non-string field(s): {', '.join(missing)}" if missing else None
        if reason:
            unreadable.append(f"{path}: unreadable: {reason.splitlines()[0]}")
        else:
            cards.append(card)
    return cards, unreadable


def not_ready_reasons(card: cardlib.Card, by_id: dict[str, cardlib.Card]) -> list[str]:
    """Why a card cannot start now; empty means ready (for a todo card)."""
    reasons = []
    if card.status == "blocked":
        reasons.append("status is blocked (reason in SESSION_LOG.md)")
    for dep, dep_status in cardlib.dependency_states(card, by_id):
        if dep_status is None:
            reasons.append(f"dependency {dep} does not exist")
        elif dep_status != "done":
            reasons.append(f"dependency {dep} is {dep_status}")
    questions = len(card.open_questions())
    if questions:
        reasons.append(f"{questions} open question{'s' if questions > 1 else ''}")
    return reasons


def sort_key(value: str, order: list[str]) -> tuple[int, str]:
    return (order.index(value), value) if value in order else (len(order), value)


def render(cards: list[cardlib.Card]) -> list[str]:
    by_id = cardlib.index_by_id(cards)
    lines = ["== Board =="]
    if not cards:
        lines.append("  (no cards)")
    width = max((len(c.id) for c in cards), default=0)
    releases = sorted({c.frontmatter["release"] for c in cards}, key=lambda r: sort_key(r, RELEASES))
    for release in releases:
        lines.append(release)
        in_release = [c for c in cards if c.frontmatter["release"] == release]
        for status in sorted({c.status for c in in_release}, key=lambda s: sort_key(s, STATUSES)):
            lines.append(f"  {status}")
            for card in sorted((c for c in in_release if c.status == status), key=lambda c: c.id):
                lines.append(f"    {card.id:<{width}}  {card.frontmatter.get('title', '')}")

    candidates = sorted((c for c in cards if c.status in ("todo", "blocked")), key=lambda c: c.id)
    reasons = {c.id: not_ready_reasons(c, by_id) for c in candidates}
    ready = [c for c in candidates if c.status == "todo" and not reasons[c.id]]
    blocked = [c for c in candidates if reasons[c.id]]

    lines += ["", "== Ready to start =="]
    lines += [f"  {c.id:<{width}}  {c.frontmatter.get('title', '')}" for c in ready] or ["  (none)"]
    lines += ["", "== Not ready =="]
    lines += [f"  {c.id:<{width}}  {'; '.join(reasons[c.id])}" for c in blocked] or ["  (none)"]
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the story card board and the cards ready to start.")
    parser.add_argument("directory", nargs="?", default="cards", help="cards directory (default: cards/)")
    args = parser.parse_args(argv)
    directory = Path(args.directory)
    if not directory.is_dir():
        print(f"{directory}: unreadable: not a directory")
        return 1
    cards, unreadable = read_cards(directory)
    for line in unreadable:
        print(line)
    if unreadable:
        print()
    print("\n".join(render(cards)))
    return 1 if unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
