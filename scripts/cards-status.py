#!/usr/bin/env python3
"""Story card board: cards by release and status, then what is ready to start.

A card is ready to start when its status is todo, it has no open question
(any non-empty line under `## Open questions` that is not a checked `- [x]`
item) and every depends_on card is done (docs/story-card-contract.md §8).
Needs the project venv: run with .venv/bin/python. Status comes only from each card's frontmatter. This script reads cards;
it does not validate them — run lint-cards.py for that.

Usage: cards-status.py [DIRECTORY] [--inbox FILE]   (default: cards/, REVIEW_INBOX.md)
Exit code: 0 when every card could be read, 1 otherwise (the review inbox summary never changes it).
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also when loaded via importlib
try:
    import cardlib  # noqa: E402
except ImportError as exc:  # yaml lives only in the project venv (CONTEXT.md §5)
    sys.exit(f"cards-status.py: missing module '{exc.name}': run with .venv/bin/python")

# Contract §6 and §2 orders.
RELEASES = ["R0", "R1", "R2", "R3", "R4", "R5"]
STATUSES = ["todo", "in_progress", "done", "blocked"]


read_cards = cardlib.read_cards
not_ready_reasons = cardlib.not_ready_reasons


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


def inbox_status_lines(inbox: Path) -> list[str]:
    """Summary of REVIEW_INBOX.md from review-inbox.py; empty if either is absent. Never fails the board."""
    script = Path(__file__).resolve().parent / "review-inbox.py"
    if not script.is_file() or not inbox.is_file():
        return []
    try:
        spec = importlib.util.spec_from_file_location("review_inbox", script)
        module = importlib.util.module_from_spec(spec)
        sys.modules["review_inbox"] = module  # dataclasses need the module registered
        spec.loader.exec_module(module)
        return module.status_lines(module.Inbox(inbox))
    except Exception:  # noqa: BLE001 — the inbox summary is informational
        return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the story card board and the cards ready to start.")
    parser.add_argument("directory", nargs="?", default="cards", help="cards directory (default: cards/)")
    parser.add_argument("--inbox", default="REVIEW_INBOX.md",
                        help="review inbox whose summary ends the output (default: REVIEW_INBOX.md; skipped when absent)")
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
    summary = inbox_status_lines(Path(args.inbox))
    if summary:
        print("\n== Review inbox ==\n  " + "\n  ".join(summary))
    return 1 if unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
