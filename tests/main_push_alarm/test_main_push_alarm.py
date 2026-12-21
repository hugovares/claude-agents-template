"""docs/examples/workflows/main-push-alarm.yml: structure, minimal permissions, and its script
run locally against a stand-in `gh` that answers like GET /repos/{o}/{r}/commits/{sha}/pulls."""
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPO_ROOT / "docs" / "examples" / "workflows" / "main-push-alarm.yml"


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def step(workflow: dict) -> dict:
    (job,) = workflow["jobs"].values()
    (only,) = job["steps"]
    return only


def test_runs_on_every_push_to_main_only(workflow):
    # PyYAML reads the bare key `on` as the boolean True (YAML 1.1).
    assert workflow[True] == {"push": {"branches": ["main"]}}


def test_permissions_are_minimal_and_read_only(workflow):
    assert workflow["permissions"] == {"contents": "read", "pull-requests": "read"}
    (job,) = workflow["jobs"].values()
    assert "permissions" not in job
    assert "uses" not in step(workflow)  # no third-party action


def test_no_expression_is_interpolated_into_the_script(workflow):
    """Values reach the script through env, never `${{ }}` inside `run` (script injection)."""
    assert "${{" not in step(workflow)["run"]


def test_asks_github_which_merged_pull_request_contains_the_commit(workflow):
    run = step(workflow)["run"]
    assert 'gh api "repos/$REPO/commits/$SHA/pulls"' in run
    assert ".merged_at != null" in run and ".base.ref ==" in run


def run_script(workflow: dict, tmp_path: Path, pulls: list, deleted: str = "false") -> subprocess.CompletedProcess:
    """The step's script, with a fake `gh` that prints `pulls` after applying the --jq filter."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (tmp_path / "pulls.json").write_text(json.dumps(pulls))
    fake = bin_dir / "gh"
    fake.write_text(f"""#!/usr/bin/env bash
echo "$@" >> "{tmp_path / 'calls'}"
while [ $# -gt 0 ]; do [ "$1" = --jq ] && filter=$2; shift; done
jq -r "$filter" "{tmp_path / 'pulls.json'}"
""")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    env = {**os.environ, **{k: str(v) for k, v in step(workflow)["env"].items()},
           "PATH": f"{bin_dir}:{os.environ['PATH']}", "GH_TOKEN": "x", "REPO": "o/r", "SHA": "abc123",
           "BRANCH": "main", "DELETED": deleted, "WAIT_SECONDS": "0"}
    return subprocess.run(["bash", "-c", step(workflow)["run"]], capture_output=True, text=True, env=env)


jq_missing = pytest.mark.skipif(subprocess.run(["which", "jq"], capture_output=True).returncode != 0,
                                reason="jq not installed (the fake gh uses it; GitHub runners have it)")


@jq_missing
def test_commit_from_a_merged_pull_request_into_main_passes(workflow, tmp_path):
    pulls = [{"number": 7, "merged_at": "2026-12-21T10:00:00Z", "base": {"ref": "main"}}]
    result = run_script(workflow, tmp_path, pulls)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "comes from a merged pull request into main" in result.stdout
    assert (tmp_path / "calls").read_text().splitlines()[0].startswith("api repos/o/r/commits/abc123/pulls")


@jq_missing
@pytest.mark.parametrize("pulls", [
    [],
    [{"number": 8, "merged_at": None, "base": {"ref": "main"}}],
    [{"number": 9, "merged_at": "2026-12-21T10:00:00Z", "base": {"ref": "develop"}}],
])
def test_direct_push_fails_after_retrying(workflow, tmp_path, pulls):
    result = run_script(workflow, tmp_path, pulls)
    assert result.returncode == 1
    assert "::error title=Push to main without a merged pull request::abc123" in result.stdout
    assert len((tmp_path / "calls").read_text().splitlines()) == int(step(workflow)["env"]["ATTEMPTS"])


@jq_missing
def test_deleting_main_fails_without_asking(workflow, tmp_path):
    result = run_script(workflow, tmp_path, [], deleted="true")
    assert result.returncode == 1
    assert "::error title=main was deleted" in result.stdout
    assert not (tmp_path / "calls").exists()
