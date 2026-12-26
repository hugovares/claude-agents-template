#!/usr/bin/env python3
"""Mechanical proof of test-first for one story card (docs/story-card-contract.md §11).

In scope: a card with `type: feature` or `critical: true`. Any other card prints
`tdd: exempt (...)` and exits 0. For an in-scope card it checks, in git history `--base..HEAD`:

  1. exactly one red checkpoint exists: a commit whose subject starts with
     `test(<ID>): failing tests for AC-`;
  2. it precedes the first `feat(<ID>)` / `fix(<ID>)` commit;
  3. it touches only test files (default patterns below, extend with --test-path);
  4. in a clean checkout of the red commit (scripts/qa-checkout.sh --rev) at least one test
     command fails;
  5. in a clean checkout of HEAD (committed + uncommitted work, like QA) every test command passes;
  6. every file the red commit changed is unchanged at HEAD, unless a commit after it carries a
     trailer `Test-change: <file> — <reason> — approved by product-qa-reviewer`.

Test commands: `--test-cmd "<cmd>"`, repeatable. Without it, every command recorded in
CONTEXT.md §5: a bullet whose bold label starts with `Run` and ends with `Tests` (any words in
between, e.g. `Run E2E Tests`), with the command in backticks:

    - **Run Tests:** `npm run test`
    - **Run E2E Tests:** `npm run test:e2e`

`--install-cmd "<cmd>"` (repeatable) runs first in each checkout (a clean checkout has no
installed dependencies), e.g. `npm ci`. Default test paths: a `tests/`, `test/`, `__tests__/`,
`e2e/` or `cypress/` directory anywhere in the path, and file names `*.test.*`, `*.spec.*`,
`test_*.py`, `*_test.py`, `*_test.go`, `*Test.java`, `*Tests.cs`.

Output: success prints one line (`tdd: red-proven (red <sha>)` or `tdd: exempt (...)`) and exits 0;
otherwise one line per problem (`tdd-check: <ID>: ...`) and exit 1; exit 2 for a usage error.
Needs `yaml` (cardlib): run with .venv/bin/python.

Usage: tdd-check.py --card <ID> [--base main] [--test-cmd "<cmd>"]... [--test-path <glob>]...
                     [--install-cmd "<cmd>"]... [--cards-dir cards] [--context CONTEXT.md] [--repo .]
"""
from __future__ import annotations

import argparse
import fnmatch
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import cardlib  # noqa: E402
except ImportError as exc:  # yaml lives only in the project venv (CONTEXT.md §5)
    sys.exit(f"tdd-check.py: missing module '{exc.name}': run with .venv/bin/python")

QA_CHECKOUT = Path(__file__).resolve().parent / "qa-checkout.sh"
TEST_DIRS = {"tests", "test", "__tests__", "e2e", "cypress"}
TEST_NAME_GLOBS = ["*.test.*", "*.spec.*", "test_*.py", "*_test.py", "*_test.go", "*Test.java", "*Tests.cs"]
TRAILER_RE = re.compile(r"^Test-change:\s+(.+?)\s+—\s+\S.*?\s+—\s+approved by product-qa-reviewer\s*$")
CONTEXT_CMD_RE = re.compile(r"^\s*-\s+\*\*Run(?: [^*:]+)? Tests:\*\*\s*`([^`]+)`")


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def is_test_file(path: str, extra: list[str]) -> bool:
    parts = path.split("/")
    if any(part in TEST_DIRS for part in parts[:-1]):
        return True
    if any(fnmatch.fnmatchcase(parts[-1], g) for g in TEST_NAME_GLOBS):
        return True
    return any(fnmatch.fnmatchcase(path, g) or path.startswith(g.rstrip("*/") + "/") for g in extra)


def context_test_commands(context: Path) -> list[str]:
    """Every test command recorded in CONTEXT.md §5 (`## 5.` section)."""
    if not context.is_file():
        return []
    commands, in_section = [], False
    for line in context.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            in_section = line.startswith("## 5.") or line.startswith("## 5 ")
            continue
        match = CONTEXT_CMD_RE.match(line) if in_section else None
        if match:
            commands.append(match.group(1).strip())
    return commands


def find_card(cards_dir: Path, card_id: str) -> cardlib.Card | None:
    for path in sorted(cards_dir.glob(f"{card_id}-*.md")):
        return cardlib.parse_card(path)
    return None


def run_in_checkout(repo: Path, rev: str | None, installs: list[str], commands: list[str]
                    ) -> tuple[list[bool], str | None]:
    """Pass/fail per test command in a clean checkout; (results, error) — error when it could not be built
    or an install command failed."""
    args = [str(QA_CHECKOUT)] + (["--rev", rev] if rev else []) + [str(repo)]
    made = subprocess.run(args, capture_output=True, text=True)
    if made.returncode != 0:
        return [], f"clean checkout failed: {made.stderr.strip() or made.stdout.strip()}"
    folder = Path(made.stdout.splitlines()[0])
    try:
        for cmd in installs:
            if subprocess.run(cmd, shell=True, cwd=folder, capture_output=True, text=True).returncode != 0:
                return [], f"install command failed in the clean checkout: {cmd}"
        return [subprocess.run(cmd, shell=True, cwd=folder, capture_output=True, text=True).returncode == 0
                for cmd in commands], None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def check(args: argparse.Namespace) -> tuple[list[str], str]:
    """(problems, success line)."""
    repo = Path(args.repo)
    cid = args.card
    card = find_card(Path(args.cards_dir), cid)
    if card is None or card.frontmatter is None:
        return [f"card file {args.cards_dir}/{cid}-*.md not found or unreadable"], ""
    fm = card.frontmatter
    if fm.get("type") != "feature" and fm.get("critical") is not True:
        return [], f"tdd: exempt (type: {fm.get('type')}, critical: {bool(fm.get('critical'))})"

    problems: list[str] = []
    log = git(repo, "log", "--reverse", "--format=%H%x1f%s", f"{args.base}..HEAD")
    if log.returncode != 0:
        return [f"cannot read history {args.base}..HEAD: {log.stderr.strip()}"], ""
    commits = [tuple(line.split("\x1f", 1)) for line in log.stdout.splitlines() if "\x1f" in line]
    red_re = re.compile(rf"^test\({re.escape(cid)}\): failing tests for AC-")
    impl_re = re.compile(rf"^(feat|fix)\({re.escape(cid)}\)")
    reds = [i for i, (_, subject) in enumerate(commits) if red_re.match(subject)]
    if not reds:
        return [f"no red checkpoint: no commit `test({cid}): failing tests for AC-1..AC-n` in {args.base}..HEAD"], ""
    if len(reds) > 1:
        problems.append(f"{len(reds)} red checkpoints found, expected exactly one")
    red_idx, red = reds[0], commits[reds[0]][0]
    impl = [i for i, (_, subject) in enumerate(commits) if impl_re.match(subject)]
    if impl and impl[0] < red_idx:
        problems.append(f"implementation before red: `{commits[impl[0]][1]}` comes before the red checkpoint")

    changed = [p for p in git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root",
                              "--no-renames", red).stdout.splitlines() if p]
    non_test = [p for p in changed if not is_test_file(p, args.test_path)]
    if non_test:
        problems.append("red checkpoint touches non-test files: " + ", ".join(non_test))
    if not changed:
        problems.append("red checkpoint changes no file")

    commands = args.test_cmd or context_test_commands(Path(args.context))
    if not commands:
        problems.append(f"no test command: pass --test-cmd or record `- **Run Tests:** `<cmd>`` in {args.context} §5")
    else:
        red_results, err = run_in_checkout(repo, red, args.install_cmd, commands)
        if err:
            problems.append(f"red commit {red[:7]}: {err}")
        elif all(red_results):
            problems.append(f"red commit {red[:7]}: every test command passed; at least one must fail")
        head_results, err = run_in_checkout(repo, None, args.install_cmd, commands)
        if err:
            problems.append(f"HEAD: {err}")
        else:
            for cmd, ok in zip(commands, head_results):
                if not ok:
                    problems.append(f"HEAD: test command failed: {cmd}")

    # Lock: red-commit files unchanged at HEAD (working tree included) unless a later commit approves it.
    if changed:
        drift = git(repo, "diff", "--name-only", "--no-renames", red, "--", *changed).stdout.splitlines()
        bodies = git(repo, "log", "--format=%B", f"{red}..HEAD").stdout.splitlines()
        approved = {m.group(1) for line in bodies if (m := TRAILER_RE.match(line))}
        for path in drift:
            if path not in approved:
                problems.append(f"locked test changed since the red checkpoint without a `Test-change:` trailer: {path}")
    return problems, f"tdd: red-proven (red {red[:7]})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mechanical proof of test-first for a story card.")
    parser.add_argument("--card", required=True, help="card ID, e.g. CAT-002")
    parser.add_argument("--base", default="main", help="base ref of the card's branch (default: main)")
    parser.add_argument("--test-cmd", action="append", default=[], help="test command, repeatable "
                        "(default: every `Run ... Tests` command of CONTEXT.md §5)")
    parser.add_argument("--test-path", action="append", default=[], help="extra test path glob or directory, repeatable")
    parser.add_argument("--install-cmd", action="append", default=[], help="runs first in each clean checkout, repeatable")
    parser.add_argument("--cards-dir", default="cards")
    parser.add_argument("--context", default="CONTEXT.md")
    parser.add_argument("--repo", default=".")
    args = parser.parse_args(argv)
    if not (Path(args.repo) / ".git").exists() and git(Path(args.repo), "rev-parse", "--git-dir").returncode != 0:
        parser.error(f"{args.repo} is not a git repository")
    problems, ok_line = check(args)
    if problems:
        for problem in problems:
            print(f"tdd-check: {args.card}: {problem}")
        return 1
    print(ok_line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
