#!/usr/bin/env bash
# Clean checkout for product-qa-reviewer: what CI will see, not the working directory.
#
# Builds a fresh folder OUTSIDE the repository from:
#   1. `git archive HEAD` — the committed tree, without anything git ignores
#      (.next/, next-env.d.ts, *.tsbuildinfo, node_modules/, build output, ...);
#   2. plus the uncommitted work: tracked files changed since HEAD and untracked files
#      that are NOT ignored, copied over it; files deleted since HEAD are removed.
# `git worktree add` would do this too, but it is human-only (CLAUDE.md §1).
#
# Prints the folder on the first line, then a one-line summary to cite in the QA report.
# Dependencies are not installed here: install from the lockfile inside the folder
# (npm ci, pnpm install --frozen-lockfile, yarn install --immutable, uv sync --frozen,
# poetry install --sync, pip install -r requirements*.txt) and run the gates there.
#
# Not covered: submodule contents and Git LFS objects (git archive leaves them out).
#
# Usage: scripts/qa-checkout.sh [REPO_DIR]        (default: current directory)
#        QA_DIR="$(scripts/qa-checkout.sh | head -n 1)"
# Exit code: 0, or 1 when REPO_DIR is not a git repository or has no commit yet.
set -euo pipefail

repo="${1:-.}"
if ! top="$(git -C "$repo" rev-parse --show-toplevel 2>/dev/null)"; then
  echo "qa-checkout: $repo is not inside a git repository" >&2
  exit 1
fi
if ! sha="$(git -C "$top" rev-parse --verify -q HEAD)"; then
  echo "qa-checkout: $top has no commit yet; git archive needs HEAD" >&2
  exit 1
fi

dest="$(mktemp -d "${TMPDIR:-/tmp}/qa-checkout.XXXXXX")"
real_top="$(cd "$top" && pwd -P)"
real_dest="$(cd "$dest" && pwd -P)"
case "$real_dest/" in
  "$real_top"/*)
    rmdir "$dest"
    echo "qa-checkout: the temporary folder would be inside the repository ($real_dest); set TMPDIR elsewhere" >&2
    exit 1 ;;
esac

git -C "$top" archive HEAD | tar -x -f - -C "$dest"

# Uncommitted work: changed tracked files (renames split into delete + add) and untracked,
# non-ignored files — NUL-separated, so any file name is safe.
list="$(mktemp)"
trap 'rm -f "$list"' EXIT
{
  git -C "$top" diff --name-only --no-renames -z --diff-filter=d HEAD
  git -C "$top" ls-files -z -o --exclude-standard
} > "$list"
copied="$(tr -cd '\0' < "$list" | wc -c | tr -d ' ')"
if [ "$copied" -gt 0 ]; then
  (cd "$top" && tar -c -f - --null -T "$list") | tar -x -f - -C "$dest"
fi

deleted=0
while IFS= read -r -d '' path; do
  rm -f "$dest/$path"
  deleted=$((deleted + 1))
done < <(git -C "$top" diff --name-only --no-renames -z --diff-filter=D HEAD)

echo "$real_dest"
echo "QA checkout: git archive of ${sha:0:12} + $copied uncommitted file(s) copied, $deleted deleted (ignored files excluded)"
