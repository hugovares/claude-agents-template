#!/usr/bin/env python3
"""Review inbox: findings from code review that triggered no rework, kept until the human triages them.

REVIEW_INBOX.md (project root) is written only by this script. Agents capture; only the human
decides what becomes a card (docs/story-card-contract.md §9.1).

Item line (fields separated by " | "; "-" when a field has no value; the text is always
last, so it may hold anything but " | ", which is rewritten to " / "):

    - RI-007 | 2026-12-25 | code-review | MINOR | CAT-002 | a1b2c3d | src/cart.ts:42 | - | <text>
      id       date         source        severity card      ref       file:line        marks  text

  source   code-review | ci-review | baseline | human
  severity MINOR | DOUBT | BLOCKER | MAJOR (BLOCKER only from ci-review; MAJOR only from ci-review and baseline:
           a local BLOCKER/MAJOR goes back for rework. `baseline` — a gap found by /assess-pipeline against
           docs/pipeline-baseline.md — uses MAJOR for a core gap and MINOR for a recommended one, never BLOCKER)
  ref      commit sha, or #<PR number> for a ci-review item
  marks    "-" or "repeated: <card> <ref>; <card> <ref>" (the same finding seen again)
  Triaged lines keep that line and add a tenth field: "promoted: <CARD-ID>" | "discarded: <reason>" | "merged: RI-NNN".

Sections: "## Open", "## Triaged", "## Captured PRs" (one line, "#12 #14": PRs already read).

Subcommands (default file REVIEW_INBOX.md in the working directory, --file to change):
  add-local --card ID --ref SHA    code-reviewer REVIEW block(s) on stdin, verbatim -> their MINOR and DOUBT lines
                                   (a round-1 MINOR/DOUBT that a later block reports [RESOLVED] is not captured;
                                   a warning when a block's FINDINGS: counts differ from the lines parsed)
  capture-ci [--ci-author LOGIN]   merged PRs not yet captured -> their "CI review:" comment findings, only from
                                   comments whose author is allowed (default github-actions; repeatable flag, or
                                   REVIEW_INBOX_CI_AUTHORS, comma-separated)
  add --source S --severity V --card ID --ref R --where FILE:LINE --text T   manual entry (T = - reads it from stdin; also how
                                   /assess-pipeline records a baseline gap: --source baseline --card - --ref -; a gap
                                   already open or triaged is skipped, so a re-run adds nothing)
  triage RI-NNN (--promoted CARD | --discarded REASON | --merged RI-NNN)     human decision
  status                           counts, and "triage due" when open > 10 or any item is repeated

CI comment contract (what capture-ci parses):
    CI review:
    FINDINGS: blocker=<n> major=<n> minor=<n> doubt=<n>
    - [SEVERITY] <file:line> — <problem> — <why> — <fix> [— owner: <agent>]
Lines that do not match are ignored and counted in a warning. A "CI review:" comment from an author
that is not allowed is ignored with a warning naming the author: anyone who can comment could otherwise
forge findings that end up in the repository and are read by later agent sessions. Limit: every workflow of
the repository that comments with GITHUB_TOKEN shares the login github-actions; that is acceptable because
adding a workflow needs write access. Never quote a secret, token or personal data value in a finding.

Dedup: an open item with the same file path and the same normalized *problem* (the text before the
first " — ", lowercased, whitespace collapsed, trailing punctuation dropped) is not added again; it is
marked "repeated". The whole text (problem — why — fix) is kept in the line. Deterministic dedup only
catches the same problem worded the same way: a paraphrased repeat is not detected, the human spots
those during triage (and uses `triage --merged`).

Exit codes: 0 (also when gh is missing or not authenticated: a warning, never a blocked session);
2 for a usage error or an unreadable inbox.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_FILE = "REVIEW_INBOX.md"
SOURCES = ("code-review", "ci-review", "baseline", "human")
SEVERITIES = ("MINOR", "DOUBT", "BLOCKER", "MAJOR")
# Severities a source may add by hand: BLOCKER only from the CI review, MAJOR also from a baseline
# assessment; a local BLOCKER/MAJOR always goes back for rework instead.
SEVERITIES_BY_SOURCE = {"ci-review": SEVERITIES, "baseline": ("MAJOR", "MINOR")}
LOCAL_SEVERITIES = ("MINOR", "DOUBT")
SEP = " | "
TRIAGE_DUE_OPEN = 10
GH_PR_LIMIT = "200"
DEFAULT_CI_AUTHORS = ("github-actions",)
CI_AUTHORS_ENV = "REVIEW_INBOX_CI_AUTHORS"

OPEN, TRIAGED, CAPTURED = "## Open", "## Triaged", "## Captured PRs"
SKELETON = f"# Review Inbox\n\n{OPEN}\n\n{TRIAGED}\n\n{CAPTURED}\n\n"

ITEM_RE = re.compile(r"^- (RI-\d{3,}) \| ")
FINDING_RE = re.compile(r"^-\s*\[(BLOCKER|MAJOR|MINOR|DOUBT)\]\s+(\S[^—]*?)\s+—\s+(.+?)\s*$")
OWNER_RE = re.compile(r"\s+—\s+owner:\s*[^—]*$")
FINDINGS_RE = re.compile(r"^FINDINGS:\s*blocker=(\d+)\s+major=(\d+)\s+minor=(\d+)\s+doubt=(\d+)\s*$")
REVIEW_RE = re.compile(r"^REVIEW:\s*(.*?)\s*$")
RESOLUTION_RE = re.compile(r"^-\s*\[(RESOLVED|OPEN)\]\s+(\S[^—]*?)(?:\s+—\s+.*)?\s*$")


class InboxError(Exception):
    """An inbox that cannot be read or a usage error: exit 2."""


@dataclass
class Item:
    id: str
    date: str
    source: str
    severity: str
    card: str
    ref: str
    where: str
    marks: str
    text: str
    outcome: str = ""

    def line(self) -> str:
        fields = [self.id, self.date, self.source, self.severity, self.card, self.ref, self.where,
                  self.marks or "-", self.text]
        if self.outcome:
            fields.append(self.outcome)
        return "- " + SEP.join(fields)

    @property
    def repeated(self) -> bool:
        return self.marks.startswith("repeated:")


@dataclass
class Finding:
    severity: str
    where: str
    text: str


def clean(value: str, default: str = "-") -> str:
    """One line, no field separator: the text a field may hold."""
    value = re.sub(r"\s+", " ", value or "").strip().replace(SEP, " / ").replace("|", "/")
    return value or default


def normalize(text: str) -> str:
    """Normalized problem: the text before the first " — " (why and fix are ignored for dedup)."""
    problem = text.split(" — ", 1)[0]
    return re.sub(r"\s+", " ", problem).strip().lower().rstrip(".;,: ")


def file_path(where: str) -> str:
    path = where.split(":", 1)[0].strip()
    return path[2:] if path.startswith("./") else path


def parse_item(line: str) -> Item | None:
    if not ITEM_RE.match(line):
        return None
    parts = line[2:].rstrip("\n").split(SEP)
    if len(parts) not in (9, 10):
        return None
    return Item(*parts[:9], outcome=parts[9] if len(parts) == 10 else "")


# ---------------------------------------------------------------- the file

class Inbox:
    """The file as a list of lines; item lines are parsed and rewritten, the rest is kept verbatim."""

    def __init__(self, path: Path):
        self.path = path
        self.exists = path.exists()
        try:
            text = path.read_text(encoding="utf-8") if self.exists else SKELETON
        except (OSError, UnicodeDecodeError) as error:
            raise InboxError(f"{path}: unreadable: {error}") from None
        self.lines = text.splitlines()

    def section(self, heading: str) -> tuple[int, int]:
        """(index of the heading, index after its last line); the heading is added when missing."""
        for start, line in enumerate(self.lines):
            if line.strip() == heading:
                end = next((i for i in range(start + 1, len(self.lines))
                            if self.lines[i].startswith("## ")), len(self.lines))
                return start, end
        if self.lines and self.lines[-1].strip():
            self.lines.append("")
        self.lines += [heading, ""]
        return len(self.lines) - 2, len(self.lines)

    def items(self, heading: str) -> list[tuple[int, Item]]:
        start, end = self.section(heading)
        return [(i, item) for i in range(start + 1, end) if (item := parse_item(self.lines[i]))]

    def all_items(self) -> list[Item]:
        return [item for heading in (OPEN, TRIAGED) for _, item in self.items(heading)]

    def next_id(self) -> str:
        numbers = [int(i.id[3:]) for i in self.all_items()]
        return f"RI-{max(numbers, default=0) + 1:03d}"

    def append(self, heading: str, line: str) -> None:
        start, end = self.section(heading)
        last = end
        while last > start + 1 and not self.lines[last - 1].strip():
            last -= 1
        if last == start + 1:  # empty section: a blank line under the heading
            self.lines.insert(last, "")
            last += 1
        self.lines.insert(last, line)
        if last + 1 >= len(self.lines) or self.lines[last + 1].strip():  # a blank line before what follows
            self.lines.insert(last + 1, "")

    def replace(self, index: int, line: str) -> None:
        self.lines[index] = line

    def remove(self, index: int) -> None:
        del self.lines[index]

    def captured(self) -> set[int]:
        start, end = self.section(CAPTURED)
        return {int(n) for line in self.lines[start + 1:end] for n in re.findall(r"#(\d+)", line)}

    def set_captured(self, numbers: set[int]) -> None:
        start, end = self.section(CAPTURED)
        body = [l for l in self.lines[start + 1:end] if not re.fullmatch(r"(\s*#\d+)+\s*", l)]
        body = [l for l in body if l.strip()]
        text = " ".join(f"#{n}" for n in sorted(numbers))
        self.lines[start + 1:end] = [""] + ([text] if numbers else []) + body + [""]

    def save(self) -> None:
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text("\n".join(self.lines).rstrip("\n") + "\n", encoding="utf-8")
        os.replace(tmp, self.path)


# ---------------------------------------------------------------- adding

def today() -> str:
    return os.environ.get("REVIEW_INBOX_DATE") or datetime.date.today().isoformat()


def add_finding(inbox: Inbox, finding: Finding, source: str, card: str, ref: str) -> str:
    """Append the finding, or mark the open item it repeats. Returns 'added', 'repeated' or 'skipped'."""
    card, ref = clean(card), clean(ref)
    if source == "baseline":
        # A gap the human already triaged (promoted, discarded, merged) must not come back on the next assessment.
        for _, item in inbox.items(TRIAGED):
            if item.source == "baseline" and file_path(item.where) == file_path(finding.where) \
                    and normalize(item.text) == normalize(finding.text):
                return "skipped"
    for index, item in inbox.items(OPEN):
        if file_path(item.where) == file_path(finding.where) and normalize(item.text) == normalize(finding.text):
            if (item.card, item.ref) == (card, ref) or f"{card} {ref}" in item.marks:
                return "skipped"  # the same capture run twice
            entry = f"{card} {ref}"
            item.marks = f"{item.marks}; {entry}" if item.repeated else f"repeated: {entry}"
            inbox.replace(index, item.line())
            return "repeated"
    inbox.append(OPEN, Item(inbox.next_id(), today(), source, finding.severity, card, ref,
                            clean(finding.where), "-", clean(finding.text)).line())
    return "added"


def parse_finding_line(line: str) -> Finding | None:
    match = FINDING_RE.match(line.strip())
    if not match:
        return None
    severity, where, rest = match.groups()
    text = clean(OWNER_RE.sub("", rest), "")
    if not text or ":" not in where and "/" not in where and "." not in where:
        return None
    return Finding(severity, clean(where), text)


def warn(message: str) -> None:
    print(f"review-inbox: warning: {message}", file=sys.stderr)


@dataclass
class Block:
    """One REVIEW block: its findings, its [RESOLVED]/[OPEN] lines and its FINDINGS: counts."""
    label: str
    skipped: bool = False
    counts: tuple[int, ...] | None = None
    findings: list[Finding] = None  # type: ignore[assignment]
    resolved: list[str] = None  # type: ignore[assignment]
    still_open: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self.findings, self.resolved, self.still_open = [], [], []


def parse_blocks(stdin: str) -> list[Block]:
    blocks: list[Block] = []
    block: Block | None = None
    for raw in stdin.splitlines():
        line = raw.strip()
        review = REVIEW_RE.match(line)
        if review:
            block = Block(f"block {len(blocks) + 1}", skipped=review.group(1).startswith("SKIPPED"))
            blocks.append(block)
            continue
        if block is None:  # lines before any REVIEW: line still count, as one block
            if not (parse_finding_line(line) or RESOLUTION_RE.match(line) or FINDINGS_RE.match(line)):
                continue
            block = Block("block 1")
            blocks.append(block)
        if block.skipped:
            continue
        counts = FINDINGS_RE.match(line)
        if counts:
            block.counts = tuple(int(n) for n in counts.groups())
            continue
        resolution = RESOLUTION_RE.match(line)
        if resolution:
            (block.resolved if resolution.group(1) == "RESOLVED" else block.still_open).append(clean(resolution.group(2)))
            continue
        finding = parse_finding_line(line)
        if finding:
            block.findings.append(finding)
    return blocks


def check_counts(blocks: list[Block]) -> None:
    """Warn when a block's FINDINGS: counts differ from the finding lines parsed: the block was edited or truncated.

    An [OPEN] line counts under the severity of the earlier block's finding at the same file:line.
    """
    order = ("BLOCKER", "MAJOR", "MINOR", "DOUBT")
    earlier: dict[str, str] = {}
    for block in blocks:
        if block.skipped:
            continue
        parsed = {v: sum(1 for f in block.findings if f.severity == v) for v in order}
        unknown = 0
        for where in block.still_open:
            severity = earlier.get(where)
            if severity:
                parsed[severity] += 1
            else:
                unknown += 1
        if block.counts is None:
            if block.findings or block.still_open:
                warn(f"{block.label}: no FINDINGS: line, so its finding lines cannot be checked; "
                     "the block was edited or truncated?")
        elif unknown:
            warn(f"{block.label}: {unknown} [OPEN] line(s) without a round-1 finding at the same file:line in the input; "
                 "the FINDINGS: counts cannot be checked (was the round-1 block left out?)")
        elif tuple(parsed[v] for v in order) != block.counts:
            said = " ".join(f"{v.lower()}={n}" for v, n in zip(order, block.counts))
            got = " ".join(f"{v.lower()}={parsed[v]}" for v in order)
            warn(f"{block.label}: FINDINGS: says {said} but {got} finding line(s) were parsed; "
                 "the block was edited or truncated? Pass the reviewer's block verbatim. What was parsed is recorded anyway")
        for finding in block.findings:
            earlier.setdefault(finding.where, finding.severity)


def local_findings(stdin: str) -> list[Finding]:
    """MINOR and DOUBT lines of the REVIEW block(s), in order; nothing for a SKIPPED block.

    A MINOR/DOUBT of an earlier block is dropped when a later block reports its file:line [RESOLVED]
    (fixed in round 2: nothing left to triage). Unresolved ones, and round-2 findings, are kept.
    Resolution is matched by file:line, so two findings on the same line are resolved together.
    """
    blocks = parse_blocks(stdin)
    check_counts(blocks)
    found: list[Finding] = []
    for index, block in enumerate(blocks):
        if block.skipped:
            continue
        resolved_later = {w for later in blocks[index + 1:] if not later.skipped for w in later.resolved}
        found += [f for f in block.findings
                  if f.severity in LOCAL_SEVERITIES and f.where not in resolved_later]
    return found


def tally(results: list[str]) -> str:
    return ", ".join(f"{results.count(k)} {k}" for k in ("added", "repeated", "skipped") if k in results) or "nothing"


def cmd_add_local(inbox: Inbox, args: argparse.Namespace) -> int:
    findings = local_findings(sys.stdin.read())
    results = [add_finding(inbox, f, "code-review", args.card, args.ref) for f in findings]
    if results:
        inbox.save()
    print(f"review inbox (code-review {args.card}): {tally(results)}")
    return 0


def cmd_add(inbox: Inbox, args: argparse.Namespace) -> int:
    if args.source == "baseline" and args.severity not in SEVERITIES_BY_SOURCE["baseline"]:
        raise InboxError(f"{args.severity} is not used by baseline items: MAJOR for a core gap, MINOR for a recommended one")
    if args.severity in ("BLOCKER", "MAJOR") and args.severity not in SEVERITIES_BY_SOURCE.get(args.source, ()):
        raise InboxError(f"{args.severity} enters the inbox only from ci-review"
                         f"{' and baseline (MAJOR)' if args.severity == 'MAJOR' else ''}: a local BLOCKER/MAJOR goes back for rework")
    if args.text == "-":  # text from stdin: a recipe pipes repository evidence through a quoted heredoc, never the shell
        args.text = sys.stdin.read()
    if not clean(args.text, "") or not clean(args.where, ""):
        raise InboxError("--where and --text must not be empty")
    result = add_finding(inbox, Finding(args.severity, args.where, args.text), args.source, args.card, args.ref)
    inbox.save()
    print(f"review inbox ({args.source}): {result}")
    return 0


# ---------------------------------------------------------------- CI capture

def ci_findings(body: str) -> tuple[list[Finding], int]:
    """(findings, ignored line count) of a comment whose first line is `CI review:`."""
    lines = body.replace("\r", "").split("\n")
    findings: list[Finding] = []
    ignored = 0
    for position, raw in enumerate(lines[1:], start=1):
        if not raw.strip():
            continue
        if position == 1 and FINDINGS_RE.match(raw.strip()):
            continue
        finding = parse_finding_line(raw)
        if finding:
            findings.append(finding)
        else:
            ignored += 1
    return findings, ignored


def ci_comment(comments: list, allowed: tuple[str, ...]) -> tuple[str | None, list[str]]:
    """(body of the latest `CI review:` comment from an allowed author, logins of the others that posted one)."""
    chosen = None
    rejected: list[str] = []
    for comment in comments:
        body = comment.get("body") if isinstance(comment, dict) else None
        if not (isinstance(body, str) and body.strip().split("\n", 1)[0].strip() == "CI review:"):
            continue
        author = comment.get("author")
        login = author.get("login") if isinstance(author, dict) else None
        if isinstance(login, str) and login.lower() in allowed:
            chosen = body.strip()
        else:
            rejected.append(clean(login if isinstance(login, str) else "", "<unknown>"))
    return chosen, rejected


def ci_authors(args: argparse.Namespace) -> tuple[str, ...]:
    """--ci-author (repeatable) wins over REVIEW_INBOX_CI_AUTHORS (comma-separated), which wins over the default."""
    raw = args.ci_author or os.environ.get(CI_AUTHORS_ENV, "").split(",")
    authors = tuple(a.strip().lower() for a in raw if a.strip())
    return authors or DEFAULT_CI_AUTHORS


def gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120)


def cmd_capture_ci(inbox: Inbox, args: argparse.Namespace) -> int:
    allowed = ci_authors(args)
    if not shutil.which("gh"):
        warn("gh is not installed: CI review capture skipped")
        return 0
    try:
        listing = gh("pr", "list", "--state", "merged", "--json", "number,headRefName", "--limit", GH_PR_LIMIT)
    except (OSError, subprocess.SubprocessError) as error:
        warn(f"gh failed ({error}): CI review capture skipped")
        return 0
    if listing.returncode != 0:
        warn(f"gh could not list merged PRs (not authenticated?): {listing.stderr.strip() or 'exit ' + str(listing.returncode)}; CI review capture skipped")
        return 0
    try:
        prs = [(int(p["number"]), str(p.get("headRefName") or "")) for p in json.loads(listing.stdout)]
    except (ValueError, KeyError, TypeError):
        warn("gh pr list returned something that is not the expected JSON: CI review capture skipped")
        return 0
    captured = inbox.captured()
    results: list[str] = []
    ignored_lines = 0
    new_prs = 0
    for number, branch in sorted(prs):
        if number in captured:
            continue
        try:
            view = gh("pr", "view", str(number), "--json", "comments")
            comments = json.loads(view.stdout).get("comments", []) if view.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
            comments = None
        if comments is None:
            warn(f"could not read the comments of PR #{number}: left for the next run")
            continue
        new_prs += 1
        captured.add(number)
        body, rejected = ci_comment(comments, allowed)
        for author in sorted(set(rejected)):
            warn(f"PR #{number}: ignored {rejected.count(author)} \"CI review:\" comment(s) from {author}, "
                 f"not an allowed author ({', '.join(allowed)}); use --ci-author or {CI_AUTHORS_ENV} if that is your CI reviewer")
        if body is None:
            continue
        findings, ignored = ci_findings(body)
        ignored_lines += ignored
        card = branch[len("agent/"):] if branch.startswith("agent/") and len(branch) > 6 else "-"
        results += [add_finding(inbox, f, "ci-review", card, f"#{number}") for f in findings]
    if new_prs:
        inbox.set_captured(captured)
        inbox.save()
    if ignored_lines:
        warn(f"{ignored_lines} line(s) of CI review comments did not match the finding format and were ignored")
    print(f"review inbox (ci-review): {new_prs} PR(s) read, {tally(results)}")
    return 0


# ---------------------------------------------------------------- triage and status

def cmd_triage(inbox: Inbox, args: argparse.Namespace) -> int:
    if args.promoted:
        outcome = f"promoted: {clean(args.promoted)}"
    elif args.discarded:
        outcome = f"discarded: {clean(args.discarded)}"
    else:
        if not re.fullmatch(r"RI-\d{3,}", args.merged) or args.merged == args.id:
            raise InboxError("--merged needs another item ID (RI-NNN)")
        if args.merged not in {i.id for i in inbox.all_items()}:
            raise InboxError(f"{args.merged} is not in the inbox")
        outcome = f"merged: {args.merged}"
    for index, item in inbox.items(OPEN):
        if item.id == args.id:
            item.outcome = outcome
            inbox.remove(index)
            inbox.append(TRIAGED, item.line())
            inbox.save()
            print(f"review inbox: {item.id} {outcome}")
            return 0
    raise InboxError(f"{args.id} is not an open item")


def status_lines(inbox: Inbox) -> list[str]:
    open_items = [i for _, i in inbox.items(OPEN)]
    triaged = [i for _, i in inbox.items(TRIAGED)]
    by = lambda values, key: " ".join(f"{v}={sum(1 for i in open_items if getattr(i, key) == v)}" for v in values)  # noqa: E731
    repeated = [i for i in open_items if i.repeated]
    outcome = lambda kind: sum(1 for i in triaged if i.outcome.startswith(kind + ":"))  # noqa: E731
    lines = [f"review inbox: open={len(open_items)} ({by(('BLOCKER', 'MAJOR', 'MINOR', 'DOUBT'), 'severity').lower()}; {by(SOURCES, 'source')}) "
             f"repeated={len(repeated)} | triaged={len(triaged)} (promoted={outcome('promoted')} "
             f"discarded={outcome('discarded')} merged={outcome('merged')})"]
    reasons = []
    if len(open_items) > TRIAGE_DUE_OPEN:
        reasons.append(f"{len(open_items)} open items (more than {TRIAGE_DUE_OPEN})")
    if repeated:
        reasons.append("repeated: " + ", ".join(i.id for i in repeated) + " (a lint rule or a test may be worth adding)")
    if reasons:
        lines.append("triage due: " + "; ".join(reasons))
    return lines


def cmd_status(inbox: Inbox, args: argparse.Namespace) -> int:
    print("\n".join(status_lines(inbox)))
    return 0


def status_for_file(path: Path) -> list[str]:
    """Status lines for cards-status.py; empty when the file is absent or unreadable (never an error)."""
    if not path.exists():
        return []
    try:
        return status_lines(Inbox(path))
    except InboxError:
        return []


# ---------------------------------------------------------------- cli

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Review inbox: capture review findings that triggered no rework.")
    parser.add_argument("--file", default=DEFAULT_FILE, help=f"inbox file (default: {DEFAULT_FILE})")
    sub = parser.add_subparsers(dest="command", required=True)
    local = sub.add_parser("add-local", help="append MINOR/DOUBT of a code-reviewer REVIEW block read from stdin")
    local.add_argument("--card", required=True)
    local.add_argument("--ref", required=True, help="commit sha reviewed")
    ci = sub.add_parser("capture-ci", help="read the CI review of merged PRs not yet captured (needs gh)")
    ci.add_argument("--ci-author", action="append", metavar="LOGIN",
                    help=f"author login allowed to post the CI review (repeatable; default: {', '.join(DEFAULT_CI_AUTHORS)}; "
                         f"env {CI_AUTHORS_ENV}, comma-separated)")
    add = sub.add_parser("add", help="manual entry")
    add.add_argument("--source", required=True, choices=SOURCES)
    add.add_argument("--severity", required=True, choices=SEVERITIES)
    add.add_argument("--card", required=True, help="card ID, or - when none")
    add.add_argument("--ref", required=True, help="commit sha or #PR")
    add.add_argument("--where", required=True, help="file:line")
    add.add_argument("--text", required=True, help="the finding, or - to read it from stdin")
    triage = sub.add_parser("triage", help="the human's decision on an open item")
    triage.add_argument("id")
    group = triage.add_mutually_exclusive_group(required=True)
    group.add_argument("--promoted", metavar="CARD-ID")
    group.add_argument("--discarded", metavar="REASON")
    group.add_argument("--merged", metavar="RI-NNN")
    sub.add_parser("status", help="counts, and 'triage due' when open > 10 or any item is repeated")
    return parser


COMMANDS = {"add-local": cmd_add_local, "capture-ci": cmd_capture_ci, "add": cmd_add,
            "triage": cmd_triage, "status": cmd_status}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](Inbox(Path(args.file)), args)
    except InboxError as error:
        print(f"review-inbox: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
