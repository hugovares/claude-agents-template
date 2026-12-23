"""Why `/orchestrate <CARD-ID>` must not start yet; used by .claude/hooks/card-branch-guard.sh.

`blocking_reason(root, card_id)` returns None when a session may start, else the message
for the human. Same readiness rules as cards-status.py "Not ready" (cardlib.not_ready_reasons),
plus the card's own status and the last SESSION_LOG.md entry for it. Needs yaml (via cardlib):
run it with the project venv (CONTEXT.md §5).
"""
from __future__ import annotations

import re
import subprocess
from datetime import datetime
from pathlib import Path

import cardlib

HEADING_TIME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2} [+-]\d{2}:\d{2})\b")
HOW_TO_FIX = ("In your terminal: edit the card, commit the change on this branch "
              "(`git add cards/<card file> && git commit`), then start a fresh Claude Code "
              "session and send the prompt again.")


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def find_card(cards: list[cardlib.Card], card_id: str) -> cardlib.Card | None:
    by_id = cardlib.index_by_id(cards)
    if card_id in by_id:
        return by_id[card_id]
    return next((c for c in cards if c.path.name.startswith(f"{card_id}-")), None)


def session_entries(text: str) -> list[tuple[str, list[str]]]:
    """(heading line, body lines) per `## ` heading outside code fences."""
    entries: list[tuple[str, list[str]]] = []
    for line, in_fence in cardlib.body_lines_outside_fences(text):
        if not in_fence and line.startswith("## "):
            entries.append((line, []))
        elif entries:
            entries[-1][1].append(line)
    return entries


def metric(lines: list[str], name: str) -> str | None:
    for line in lines:
        m = re.match(rf"^\s*-\s+{name}:\s*(.*?)\s*$", line)
        if m:
            return m.group(1)
    return None


def last_entry_for(text: str, card_id: str) -> tuple[str, list[str]] | None:
    """The newest entry whose `- card:` metric (or heading suffix `— <id>`) is the card."""
    for heading, lines in reversed(session_entries(text)):
        card = metric(lines, "card")
        if card == card_id or (card is None and heading.rstrip().endswith(f"— {card_id}")):
            return heading, lines
    return None


def entry_is_answered(root: Path, heading: str, card_rel: str) -> bool:
    """True when a commit after the one that introduced the entry touches the card file.

    The commit that added the entry does not count, even if it also edited the card (the
    session's own wip commit). An entry not committed yet falls back to its heading time
    against the card's last commit time, both timezone-aware.
    """
    added = git(root, "log", "-1", "--format=%H", "-S", heading, "--", "SESSION_LOG.md")
    if added:
        return bool(git(root, "rev-list", f"{added}..HEAD", "--", card_rel))
    m = HEADING_TIME_RE.match(heading[3:].strip())
    committed = git(root, "log", "-1", "--format=%cI", "--", card_rel)
    if not m or not committed:
        return False
    entry_time = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M %z")
    return datetime.fromisoformat(committed) > entry_time


def quoted(lines: list[str]) -> str:
    return "\n".join(f"    {line}" for line in lines)


def blocking_reason(root: Path, card_id: str) -> str | None:
    head = f"/orchestrate {card_id} was not sent"
    cards_dir = root / "cards"
    cards, _unreadable = cardlib.read_cards(cards_dir) if cards_dir.is_dir() else ([], [])
    card = find_card(cards, card_id)
    if card is None:
        return (f"{head}: no readable card file for {card_id} under cards/.\n"
                "Create or fix the card, commit it, then start a fresh Claude Code session.")
    if card.status in ("done", "blocked"):
        return (f"{head}: {card_id} has status '{card.status}' ({card.path.name}).\n"
                "Only a todo or in_progress card starts a session. To reopen it, edit the status in "
                "the card, commit the change, then start a fresh Claude Code session.")

    reasons = cardlib.not_ready_reasons(card, cardlib.index_by_id(cards))
    if reasons:
        detail = [f"  - {r}" for r in reasons if not r.endswith(("open question", "open questions"))]
        questions = card.open_questions()
        if questions:
            detail += ["  Open questions (under '## Open questions' in " + card.path.name + "):",
                       quoted(questions)]
        return f"{head}: {card_id} is not ready to start.\n" + "\n".join(detail) + f"\n{HOW_TO_FIX}"

    log = root / "SESSION_LOG.md"
    entry = last_entry_for(log.read_text(encoding="utf-8"), card_id) if log.is_file() else None
    if entry and (metric(entry[1], "outcome") or "").startswith("blocked-"):
        heading, lines = entry
        if not entry_is_answered(root, heading, card.path.relative_to(root).as_posix()):
            pending = [l.strip() for l in lines if re.match(r"^\s*-\s+(Blocked|Next):", l)]
            return (f"{head}: the last SESSION_LOG.md entry for {card_id} ended "
                    f"'{metric(lines, 'outcome')}' and the card has no commit since.\n"
                    f"  {heading}\n{quoted(pending)}\n"
                    "A fresh session would ask the same question again. Answer it in the card "
                    f"(or its notes), then commit: decisions count only once committed.\n{HOW_TO_FIX}")
    return None
