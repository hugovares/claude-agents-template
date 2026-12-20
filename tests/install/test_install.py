import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "install.sh"
REQ_WARNING = "requirements-dev.txt already exists"


def install(target: Path) -> subprocess.CompletedProcess:
    result = subprocess.run(["bash", str(SCRIPT), str(target)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result


def pycache_lines(target: Path) -> list[str]:
    return [l for l in (target / ".gitignore").read_text().splitlines() if l.strip() == "__pycache__/"]


def test_fresh_install_copies_requirements_and_ignores_pycache(tmp_path):
    result = install(tmp_path)
    assert (tmp_path / "requirements-dev.txt").read_text() == (REPO_ROOT / "requirements-dev.txt").read_text()
    assert REQ_WARNING not in result.stdout + result.stderr
    assert pycache_lines(tmp_path) == ["__pycache__/"]


def test_reinstall_is_silent_about_identical_requirements_and_does_not_duplicate(tmp_path):
    install(tmp_path)
    result = install(tmp_path)
    assert REQ_WARNING not in result.stdout + result.stderr
    assert "added __pycache__/" not in result.stdout
    assert pycache_lines(tmp_path) == ["__pycache__/"]


def test_project_owned_requirements_still_warns_and_is_kept(tmp_path):
    (tmp_path / "requirements-dev.txt").write_text("pytest==8.0.0\n")
    result = install(tmp_path)
    assert REQ_WARNING in result.stderr
    assert (tmp_path / "requirements-dev.txt").read_text() == "pytest==8.0.0\n"


def test_existing_gitignore_without_trailing_newline_is_appended_once(tmp_path):
    (tmp_path / ".gitignore").write_text("node_modules/\n.env")
    install(tmp_path)
    install(tmp_path)
    assert (tmp_path / ".gitignore").read_text() == "node_modules/\n.env\n__pycache__/\n"
