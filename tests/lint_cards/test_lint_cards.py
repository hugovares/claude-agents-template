import subprocess
import sys
from pathlib import Path

import pytest

from conftest import LINTER_PATH, REPO_ROOT

FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLES = REPO_ROOT / "examples" / "cards"

RULES = {
    "a": "a/schema",
    "b": "b/filename",
    "c": "c/sections",
    "d": "d/scenarios",
    "e": "e/steps",
    "f": "f/vague-term",
    "g": "g/missing-dep",
    "h": "h/cycle",
    "i": "i/duplicate-id",
    "j": "j/open-questions",
    "k": "k/dep-status",
    "l": "l/pipeline-id",
}


def run(linter, path, allow_external_deps=False):
    return linter.lint(linter.collect_files([str(path)]), allow_external_deps)


def example_files(linter):
    """The sample cards in examples/cards/ itself: r0/ is a separate set (tests/r0_cards/) with its own IDs."""
    return sorted(p for p in EXAMPLES.glob("*.md"))


def errors(problems):
    return [p for p in problems if not p.warning]


def test_valid_fixtures_have_no_problems(linter):
    assert run(linter, FIXTURES / "valid") == []


def test_examples_pass_with_external_deps_allowed(linter):
    problems = linter.lint(example_files(linter), allow_external_deps=True)
    assert errors(problems) == []
    # The examples depend on CAT-001, CHK-001 and CHK-002, which are not in the set.
    assert sorted(p.message.split()[1].rstrip(",") for p in problems) == ["CAT-001", "CHK-001", "CHK-002"]
    assert {p.rule for p in problems} == {"g/missing-dep"}


def test_examples_fail_rule_g_by_default(linter):
    problems = linter.lint(example_files(linter))
    assert [p.rule for p in errors(problems)] == ["g/missing-dep"] * 3


@pytest.mark.parametrize("rule_dir,rule", sorted(RULES.items()))
def test_each_invalid_fixture_yields_exactly_its_rule(linter, rule_dir, rule):
    problems = run(linter, FIXTURES / "invalid" / rule_dir)
    assert [p.rule for p in problems] == [rule], [str(p) for p in problems]
    assert not problems[0].warning


def test_whole_invalid_folder_yields_one_error_per_rule(linter):
    problems = run(linter, FIXTURES / "invalid")
    assert sorted(p.rule for p in problems) == sorted(RULES.values())


def test_cycle_message_shows_the_cycle(linter):
    (problem,) = run(linter, FIXTURES / "invalid" / "h")
    assert "MKT-108 -> MKT-109 -> MKT-108" in problem.message


def test_vague_term_is_named(linter):
    (problem,) = run(linter, FIXTURES / "invalid" / "f")
    assert "'quickly'" in problem.message and "AC-2" in problem.message


def test_done_card_on_non_done_dependency_is_a_warning(linter):
    problems = run(linter, FIXTURES / "warnings" / "k")
    assert [(p.rule, p.warning) for p in problems] == [("k/dep-status", True)]


@pytest.mark.parametrize("text,expected", [
    ("Then it works properly", ["properly"]),
    ("Then it is FAST", ["FAST"]),
    ("Then the menu is user-friendly", ["user-friendly"]),
    ("Then colors, sizes and so on", ["and so on"]),
    ("Then the breakfast menu is shown", []),       # whole word only
    ("Then the error is incorrectly shown", []),    # whole word only
])
def test_vague_term_matching_is_whole_word_and_case_insensitive(linter, text, expected):
    assert [m.group(1) for m in linter.VAGUE_RE.finditer(text)] == expected


def test_and_lines_after_then_are_checked_but_not_after_given(linter, tmp_path):
    src = (FIXTURES / "valid" / "CART-001-subscribe-done.md").read_text(encoding="utf-8")
    src = src.replace("  Given the footer newsletter form is visible\n  When the shopper submits \"ana",
                      "  Given the footer newsletter form is visible\n  And the page loads quickly\n"
                      "  When the shopper submits \"ana", 1)
    card = tmp_path / "CART-001-x.md"
    card.write_text(src, encoding="utf-8")
    assert run(linter, card) == []
    card.write_text(src.replace('And the form shows "Inscrição confirmada"',
                                "And the form is shown nicely etc"), encoding="utf-8")
    assert [p.rule for p in run(linter, card)] == ["f/vague-term"]


def run_files(linter, *paths):
    files = linter.collect_files([str(p) for p in paths])
    return linter.lint(files, context=linter.context_files([str(p) for p in paths], files))


def test_named_file_resolves_deps_against_its_directory(linter):
    assert run_files(linter, FIXTURES / "valid" / "CART-002-subscribe-in-progress.md") == []


@pytest.mark.parametrize("rule_dir,file_name,rule", [
    ("k", "MKT-112-in-progress-on-todo.md", "k/dep-status"),
    ("h", "MKT-109-cycle-b.md", "h/cycle"),
    ("i", "MKT-110-first.md", "i/duplicate-id"),
])
def test_named_file_reports_only_its_own_cross_card_problems(linter, rule_dir, file_name, rule):
    target = FIXTURES / "invalid" / rule_dir / file_name
    problems = run_files(linter, target)
    assert [(p.path, p.rule) for p in problems] == [(target, rule)]


def test_sibling_problems_are_not_reported(linter):
    # MKT-113 is the healthy dependency; MKT-112's k error belongs to MKT-112 only.
    assert run_files(linter, FIXTURES / "invalid" / "k" / "MKT-113-todo-dependency.md") == []


def cli(*args, specs=True):
    extra = ["--specs-dir", str(FIXTURES / "specs")] if specs else []
    return subprocess.run([sys.executable, str(LINTER_PATH), *extra, *map(str, args)],
                          capture_output=True, text=True, cwd=REPO_ROOT)


def test_cli_exit_codes_and_output_format():
    ok = cli("--allow-external-deps", *sorted(EXAMPLES.glob("*.md")))  # r0/ is a separate set
    assert ok.returncode == 0
    assert ok.stdout.splitlines()[-1] == "3 cards, 0 errors, 3 warnings"

    bad = cli(FIXTURES / "invalid" / "f")
    assert bad.returncode == 1
    first, summary = bad.stdout.splitlines()
    assert first.startswith(f"{FIXTURES / 'invalid' / 'f' / 'MKT-106-vague-then.md'}:f/vague-term: ")
    assert summary == "1 cards, 1 errors, 0 warnings"

    warn = cli(FIXTURES / "warnings" / "k")
    assert warn.returncode == 0
    assert ":k/dep-status: warning: " in warn.stdout

    single = cli(FIXTURES / "valid" / "CART-002-subscribe-in-progress.md")
    assert single.returncode == 0, single.stdout
    assert single.stdout.splitlines()[-1] == "1 cards, 0 errors, 0 warnings"

    missing = cli("does-not-exist")
    assert missing.returncode == 2


J_FIXTURE = FIXTURES / "invalid" / "j" / "MKT-111-open-question.md"


@pytest.mark.parametrize("question,is_open", [
    ("- Which e-mail provider?", True),        # plain bullet
    ("Which e-mail provider?", True),          # not even a bullet
    ("<!-- none -->", True),                   # strict: no comment exception
    ("- [x] Which e-mail provider? Mailgun.", False),
    ("- [X] Which e-mail provider? Mailgun.", False),
])
def test_rule_j_open_question_forms(linter, tmp_path, question, is_open):
    card = tmp_path / J_FIXTURE.name
    card.write_text(J_FIXTURE.read_text().replace("- [ ] Which e-mail provider?", question))
    assert [p.rule for p in run(linter, card)] == (["j/open-questions"] if is_open else [])


def test_missing_yaml_prints_a_one_line_hint_not_a_traceback():
    code = ('import sys, runpy; sys.modules["yaml"] = None; sys.argv = [sys.argv[1]]; '
            'runpy.run_path(sys.argv[0], run_name="__main__")')
    result = subprocess.run([sys.executable, "-c", code, str(LINTER_PATH)], capture_output=True, text=True)
    assert result.returncode == 1
    assert result.stderr.strip() == "lint-cards.py: missing module 'yaml': run with .venv/bin/python"
    assert "Traceback" not in result.stderr


def test_unknown_pipeline_id_is_named_and_known_one_passes(linter):
    (problem,) = run(linter, FIXTURES / "invalid" / "l")
    assert "PIPE-GATE-99" in problem.message and "PIPE-WFSEC-02" not in problem.message


def test_malformed_pipeline_id_fails_the_schema(linter, tmp_path):
    card = (FIXTURES / "valid" / "CART-001-subscribe-done.md").read_text()
    bad = tmp_path / "CART-001-subscribe-done.md"
    bad.write_text(card.replace("PIPE-GATE-03", "pipe-gate-3"))
    problems = linter.lint([bad])
    assert [p.rule for p in problems] == ["a/schema"]


def test_pipeline_field_without_the_baseline_file_is_an_error(linter, monkeypatch, tmp_path):
    monkeypatch.setattr(linter, "PIPELINE_BASELINE_PATH", tmp_path / "missing.md")
    problems = linter.lint(linter.collect_files([str(FIXTURES / "valid" / "CART-001-subscribe-done.md")]))
    assert [p.rule for p in problems] == ["l/pipeline-id"]


# ---- `spec:` (contract §2, §11) ----

FEATURE_CARD = (FIXTURES / "valid" / "CART-002-subscribe-in-progress.md").read_text()


def spec_card(tmp_path, status="in_progress", spec_line="spec: my-capability", card_id="CART-002"):
    text = FEATURE_CARD.replace("status: in_progress", f"status: {status}")
    text = text.replace("spec: sample\n", f"{spec_line}\n" if spec_line else "")
    path = tmp_path / "cards" / f"CART-002-subscribe.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    return path


def lint_spec(linter, tmp_path, path):
    return [p for p in linter.lint([path], specs_dir=tmp_path / "specs") if p.rule != "g/missing-dep"]


def test_feature_card_without_spec_fails_the_schema(linter, tmp_path):
    problems = lint_spec(linter, tmp_path, spec_card(tmp_path, spec_line=""))
    assert [p.rule for p in problems] == ["a/schema"]
    assert "'spec' is a required property" in problems[0].message


def test_non_feature_card_needs_no_spec(linter, tmp_path):
    path = spec_card(tmp_path, spec_line="")
    path.write_text(path.read_text().replace("type: feature", "type: chore"))
    assert lint_spec(linter, tmp_path, path) == []


def test_spec_name_must_be_kebab_case(linter, tmp_path):
    problems = lint_spec(linter, tmp_path, spec_card(tmp_path, spec_line="spec: My_Capability"))
    assert [p.rule for p in problems] == ["a/schema"]


def test_todo_card_needs_no_spec_file(linter, tmp_path):
    assert lint_spec(linter, tmp_path, spec_card(tmp_path, status="todo")) == []


def test_in_progress_card_needs_the_spec_file(linter, tmp_path):
    problems = lint_spec(linter, tmp_path, spec_card(tmp_path))
    assert [p.rule for p in problems] == ["m/spec"]
    assert "my-capability.md does not exist" in problems[0].message


def test_in_progress_card_with_its_spec_passes(linter, tmp_path):
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "my-capability.md").write_text("# Spec\n")
    assert lint_spec(linter, tmp_path, spec_card(tmp_path)) == []


def test_done_card_spec_must_mention_the_card_id(linter, tmp_path):
    (tmp_path / "specs").mkdir()
    spec = tmp_path / "specs" / "my-capability.md"
    spec.write_text("# Spec\nNothing about the card.\n")
    problems = lint_spec(linter, tmp_path, spec_card(tmp_path, status="done"))
    assert [p.rule for p in problems] == ["m/spec"] and "does not mention CART-002" in problems[0].message
    spec.write_text("# Spec\n| Behaviour | CART-002 | AC-1 | tests/x |\n")
    assert lint_spec(linter, tmp_path, spec_card(tmp_path, status="done")) == []


def test_cli_specs_dir_option(tmp_path):
    path = spec_card(tmp_path)
    bad = cli("--specs-dir", tmp_path / "specs", "--allow-external-deps", path, specs=False)
    assert bad.returncode == 1 and ":m/spec:" in bad.stdout


def test_example_cards_name_a_spec_that_exists():
    for card_file, spec in (("CAT-002-browse-products-by-category.md", "catalog-browsing"),
                            ("CHK-003-pay-with-pix-in-sandbox.md", "checkout-pix")):
        assert f"\nspec: {spec}\n" in (EXAMPLES / card_file).read_text()
        assert (REPO_ROOT / "docs" / "specs" / f"{spec}.md").is_file()
