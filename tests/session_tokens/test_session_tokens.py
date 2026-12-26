"""scripts/session-tokens.py: measured token usage from a synthetic transcript fixture.

Fixture (tests/session_tokens/fixtures/projects/-Users-dev-shop/), shaped like Claude Code's
transcripts, with no real content:
  session: msg_main_1 written as 3 lines (one per content block), msg_main_2, a call with no
           message.id (keyed by requestId), an assistant line without usage (model
           `<synthetic>`), a compact_boundary record, and a line cut mid-write; every real call
           on claude-sonnet-5-5.
  subagents: backend-architect twice (agent-aaa111 with a duplicated line, on
             claude-sonnet-5-5; agent-ccc333 on claude-haiku-5-5), product-qa-reviewer once
             (claude-opus-5-5); model-calls/ must be ignored.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "session-tokens.py"
TEMPLATE = REPO_ROOT / "SESSION_LOG.md.template"
PROJECTS = Path(__file__).resolve().parent / "fixtures" / "projects"
SESSION = "11111111-2222-3333-4444-555555555555"
TRANSCRIPT = PROJECTS / "-Users-dev-shop" / f"{SESSION}.jsonl"

EXPECTED_LOG = """\
  - design: orchestration-skill-v4 (session: claude-sonnet-5-5)
  - agents:
    - backend-architect: model=claude-sonnet-5-5+claude-haiku-5-5 tokens=13204 (in=4 cc=5100 cr=7000 out=1100)
    - product-qa-reviewer: model=claude-opus-5-5 tokens=3204 (in=4 cc=3000 cr=0 out=200)
  - session_total: tokens=19474 (in=14 cc=9300 cr=8500 out=1660)
"""


@pytest.fixture(scope="module")
def tokens():
    spec = importlib.util.spec_from_file_location("session_tokens", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["session_tokens"] = module
    spec.loader.exec_module(module)
    return module


def run(*args: str, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR")}
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)


def config_dir_env() -> dict:
    return {"CLAUDE_CONFIG_DIR": str(PROJECTS.parent)}


def test_one_call_written_as_several_lines_is_counted_once(tokens):
    usage = tokens.read_usage(TRANSCRIPT)
    assert usage.calls == 3
    assert usage.parts == {"in": 6, "cc": 1200, "cr": 1500, "out": 360}
    assert usage.total == 3066


def test_subagent_duplicates_are_counted_once(tokens):
    usage = tokens.read_usage(TRANSCRIPT.with_suffix("") / "subagents" / "agent-aaa111.jsonl")
    assert usage.calls == 2
    assert usage.parts == {"in": 3, "cc": 5100, "cr": 5000, "out": 1000}


def test_collect_reads_session_then_subagents_by_type_and_ignores_model_calls(tokens):
    items = tokens.collect(TRANSCRIPT)
    assert [(i.label, i.path.name) for i in items] == [
        ("session", f"{SESSION}.jsonl"),
        ("backend-architect", "agent-aaa111.jsonl"),
        ("product-qa-reviewer", "agent-bbb222.jsonl"),
        ("backend-architect", "agent-ccc333.jsonl"),
    ]


def test_log_lines_by_session_id_with_parts_and_runs_of_a_type_summed():
    result = run("--session", SESSION, "--log", env_extra=config_dir_env())
    assert result.returncode == 0, result.stderr
    assert result.stdout == EXPECTED_LOG


def test_session_id_from_environment():
    result = run("--log", env_extra={**config_dir_env(), "CLAUDE_CODE_SESSION_ID": SESSION})
    assert result.returncode == 0, result.stderr
    assert result.stdout == EXPECTED_LOG


def test_transcript_path_instead_of_id():
    result = run("--transcript", str(TRANSCRIPT), "--log")
    assert result.stdout == EXPECTED_LOG


def test_table_has_every_transcript_and_the_total():
    result = run("--transcript", str(TRANSCRIPT))
    assert result.returncode == 0
    lines = result.stdout.splitlines()
    assert lines[0].split() == ["transcript", "calls", "in", "cc", "cr", "out", "total"]
    assert lines[2].split() == ["session", "3", "6", "1200", "1500", "360", "3066"]
    assert lines[3].split() == ["backend-architect", "(agent-aaa111)", "2", "3", "5100", "5000", "1000", "11103"]
    assert lines[-1].split() == ["session_total", "7", "14", "9300", "8500", "1660", "19474"]


def test_session_without_subagents(tmp_path):
    transcript = tmp_path / "solo.jsonl"
    shutil.copy(TRANSCRIPT, transcript)
    result = run("--transcript", str(transcript), "--log")
    assert result.stdout == ("  - design: orchestration-skill-v4 (session: claude-sonnet-5-5)\n"
                             "  - agents: none\n"
                             "  - session_total: tokens=3066 (in=6 cc=1200 cr=1500 out=360)\n")


def test_unknown_agent_type_when_meta_is_missing(tmp_path):
    transcript = tmp_path / "s.jsonl"
    shutil.copy(TRANSCRIPT, transcript)
    (tmp_path / "s" / "subagents").mkdir(parents=True)
    shutil.copy(TRANSCRIPT.with_suffix("") / "subagents" / "agent-bbb222.jsonl", tmp_path / "s" / "subagents")
    result = run("--transcript", str(transcript), "--log")
    assert "    - unknown-agent: model=claude-opus-5-5 tokens=3204 (in=4 cc=3000 cr=0 out=200)\n" in result.stdout


def test_no_session_exits_1_and_estimates_nothing():
    result = run("--log")
    assert result.returncode == 1
    assert result.stdout == ""
    assert "no session" in result.stderr


def test_unknown_session_exits_1():
    result = run("--session", "nope", env_extra=config_dir_env())
    assert result.returncode == 1
    assert result.stdout == ""
    assert "no transcript nope.jsonl" in result.stderr


def test_missing_transcript_file_exits_1(tmp_path):
    result = run("--transcript", str(tmp_path / "missing.jsonl"))
    assert result.returncode == 1
    assert "no such file" in result.stderr


def test_session_in_two_projects_is_ambiguous(tmp_path):
    for project in ("-a", "-b"):
        (tmp_path / "projects" / project).mkdir(parents=True)
        shutil.copy(TRANSCRIPT, tmp_path / "projects" / project / f"{SESSION}.jsonl")
    result = run("--session", SESSION, env_extra={"CLAUDE_CONFIG_DIR": str(tmp_path)})
    assert result.returncode == 1
    assert "several projects" in result.stderr


def test_template_defines_the_tokens_value():
    text = TEMPLATE.read_text()
    assert "tokens=<total> (in=<n> cc=<n> cr=<n> out=<n>)" in text
    assert "session-tokens.py" in text


def write_session(path: Path, models: list[str]) -> Path:
    """A one-transcript session with one call per model, in order."""
    lines = [json.dumps({"type": "assistant", "message": {
        "id": f"msg_{i}", "model": model,
        "usage": {"input_tokens": 1, "cache_creation_input_tokens": 0,
                  "cache_read_input_tokens": 0, "output_tokens": 1}}})
             for i, model in enumerate(models)]
    path.write_text("\n".join(lines) + "\n")
    return path


def test_session_end_protocol_design_line_from_the_fixture():
    """The line session-protocol.md §End copies into the entry: design from the template's
    single definition, model from the main transcript's message.model (not the subagents')."""
    result = run("--transcript", str(TRANSCRIPT), "--log")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[0] == "  - design: orchestration-skill-v4 (session: claude-sonnet-5-5)"


def test_synthetic_model_is_not_a_model(tokens):
    assert tokens.read_usage(TRANSCRIPT).models == ["claude-sonnet-5-5"]


def test_model_switch_mid_session_joins_models_in_order_of_first_use(tmp_path):
    transcript = write_session(tmp_path / "s.jsonl", ["claude-sonnet-5", "<synthetic>", "claude-sonnet-5-5",
                                                      "claude-sonnet-5"])
    result = run("--transcript", str(transcript), "--log")
    assert result.stdout.splitlines()[0] == \
        "  - design: orchestration-skill-v4 (session: claude-sonnet-5+claude-sonnet-5-5)"


def test_no_model_in_transcript_is_unknown_not_guessed(tmp_path):
    transcript = write_session(tmp_path / "s.jsonl", ["<synthetic>"])
    result = run("--transcript", str(transcript), "--log")
    assert result.stdout.splitlines()[0] == "  - design: orchestration-skill-v4 (session: ?)"


def test_design_override_for_an_experiment():
    result = run("--transcript", str(TRANSCRIPT), "--log", "--design", "skill-v2-no-triage")
    assert result.stdout.splitlines()[0] == "  - design: skill-v2-no-triage (session: claude-sonnet-5-5)"


def test_empty_design_override_is_refused():
    result = run("--transcript", str(TRANSCRIPT), "--log", "--design", " ")
    assert result.returncode == 2
    assert result.stdout == ""


def test_template_and_docs_follow_the_single_design_definition(tokens):
    """DESIGN is defined once, in the script; the template's example and the protocol use it."""
    assert f"  - design: {tokens.DESIGN} (session: " in TEMPLATE.read_text()
    delivery = (REPO_ROOT / ".claude" / "skills" / "orchestrate" / "reference" / "delivery.md").read_text()
    assert "--design" in delivery and "session-tokens.py" in delivery
