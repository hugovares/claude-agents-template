"""scripts/qa-checkout.sh: a clean folder from git archive HEAD + uncommitted, non-ignored work."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "qa-checkout.sh"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    git(tmp_path, "init", "-q", "-b", "agent/INFRA-002", str(path))
    (path / ".gitignore").write_text(".next/\nnext-env.d.ts\n*.tsbuildinfo\nnode_modules/\n")
    (path / "src").mkdir()
    (path / "src" / "app.ts").write_text("export const a = 1;\n")
    (path / "src" / "old.ts").write_text("old\n")
    (path / "package-lock.json").write_text("{}\n")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "init")
    return path


@pytest.fixture
def tmpdir_env(tmp_path):
    outside = tmp_path / "tmp"
    outside.mkdir()
    return {**os.environ, "TMPDIR": str(outside)}


def checkout(repo: Path, env: dict) -> tuple[Path, str]:
    result = subprocess.run([str(SCRIPT), str(repo)], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    first, summary = result.stdout.splitlines()
    return Path(first), summary


def files(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def test_ignored_build_artifacts_are_left_out(repo, tmpdir_env):
    (repo / "next-env.d.ts").write_text("/// <reference types='next' />\n")
    (repo / "tsconfig.tsbuildinfo").write_text("{}")
    (repo / ".next" / "types").mkdir(parents=True)
    (repo / ".next" / "types" / "routes.d.ts").write_text("x")
    (repo / "node_modules" / "pkg").mkdir(parents=True)
    (repo / "node_modules" / "pkg" / "index.js").write_text("x")
    folder, _ = checkout(repo, tmpdir_env)
    assert files(folder) == {".gitignore", "src/app.ts", "src/old.ts", "package-lock.json"}


def test_uncommitted_work_is_included(repo, tmpdir_env):
    (repo / "src" / "app.ts").write_text("export const a = 2;\n")
    (repo / "src" / "new.ts").write_text("new\n")
    (repo / "src" / "old.ts").unlink()
    (repo / "staged.ts").write_text("staged\n")
    git(repo, "add", "staged.ts")
    folder, summary = checkout(repo, tmpdir_env)
    assert (folder / "src" / "app.ts").read_text() == "export const a = 2;\n"
    assert (folder / "src" / "new.ts").read_text() == "new\n"
    assert (folder / "staged.ts").exists()
    assert not (folder / "src" / "old.ts").exists()
    assert "3 uncommitted file(s) copied, 1 deleted" in summary


def test_rename_removes_the_old_path(repo, tmpdir_env):
    git(repo, "mv", "src/old.ts", "src/renamed.ts")
    folder, _ = checkout(repo, tmpdir_env)
    assert (folder / "src" / "renamed.ts").exists()
    assert not (folder / "src" / "old.ts").exists()


def test_file_names_with_spaces_and_newlines(repo, tmpdir_env):
    (repo / "src" / "a b.ts").write_text("1")
    (repo / "src" / "line\nbreak.ts").write_text("2")
    folder, _ = checkout(repo, tmpdir_env)
    assert (folder / "src" / "a b.ts").read_text() == "1"
    assert (folder / "src" / "line\nbreak.ts").read_text() == "2"


def test_folder_is_outside_the_repository_and_summary_cites_the_commit(repo, tmpdir_env):
    sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                         text=True, check=True).stdout.strip()
    folder, summary = checkout(repo, tmpdir_env)
    assert not str(folder.resolve()).startswith(str(repo.resolve()) + os.sep)
    assert summary.startswith(f"QA checkout: git archive of {sha[:12]} + 0 uncommitted file(s)")
    assert "ignored files excluded" in summary


def test_works_from_a_subdirectory(repo, tmpdir_env):
    folder, _ = checkout(repo / "src", tmpdir_env)
    assert "src/app.ts" in files(folder)


def test_tmpdir_inside_the_repository_is_refused(repo):
    inside = repo / "tmp"
    inside.mkdir()
    result = subprocess.run([str(SCRIPT), str(repo)], capture_output=True, text=True,
                            env={**os.environ, "TMPDIR": str(inside)})
    assert result.returncode == 1
    assert "inside the repository" in result.stderr
    assert list(inside.iterdir()) == []


def test_not_a_repository_exits_1(tmp_path, tmpdir_env):
    result = subprocess.run([str(SCRIPT), str(tmp_path)], capture_output=True, text=True, env=tmpdir_env)
    assert result.returncode == 1
    assert "not inside a git repository" in result.stderr


def test_repository_without_commit_exits_1(tmp_path, tmpdir_env):
    empty = tmp_path / "empty"
    git(tmp_path, "init", "-q", str(empty))
    result = subprocess.run([str(SCRIPT), str(empty)], capture_output=True, text=True, env=tmpdir_env)
    assert result.returncode == 1
    assert "no commit yet" in result.stderr


def test_script_is_executable():
    assert os.access(SCRIPT, os.X_OK)
    assert shutil.which("tar")


def test_rev_archives_that_commit_without_uncommitted_work(repo, tmpdir_env):
    first = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (repo / "src" / "later.ts").write_text("later\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "second")
    (repo / "src" / "wip.ts").write_text("uncommitted\n")
    result = subprocess.run([str(SCRIPT), "--rev", first, str(repo)], capture_output=True, text=True, env=tmpdir_env)
    assert result.returncode == 0, result.stderr
    folder, summary = result.stdout.splitlines()
    assert files(Path(folder)) == {".gitignore", "src/app.ts", "src/old.ts", "package-lock.json"}
    assert first[:12] in summary and "(--rev)" in summary


def test_rev_unknown_commit_exits_1(repo, tmpdir_env):
    result = subprocess.run([str(SCRIPT), "--rev", "deadbeef", str(repo)], capture_output=True, text=True, env=tmpdir_env)
    assert result.returncode == 1
    assert "unknown commit" in result.stderr
