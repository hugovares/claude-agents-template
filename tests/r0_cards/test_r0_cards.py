"""The suggested R0 backlog in examples/cards/r0/: it must lint as a set and stay generic."""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
R0 = REPO_ROOT / "examples" / "cards" / "r0"
CARDS = sorted(R0.glob("*.md"))
BASELINE = (REPO_ROOT / "docs" / "pipeline-baseline.md").read_text()
LEVELS = dict(re.findall(r"^\|\s*`(PIPE-[A-Z0-9]+-\d\d)`\s*\|\s*(core|recommended|optional)\s*\|", BASELINE, re.MULTILINE))
# A vendor or a real project may appear only on a line that says it is an example.
VENDORS = re.compile(r"vercel|neon\b|neondatabase|sentry|netlify|supabase|aws\b|azure|gcp|cloudflare|heroku|"
                     r"terraform|opentofu|hcp|postgres|next\.?js|nodejs|node\.js|npm|dependabot|renovate", re.IGNORECASE)
NEVER = re.compile(r"virah|storelab|hugovares|INFRA-0(1[2-9]|[2-9]\d)", re.IGNORECASE)
EXAMPLE_LINE = re.compile(r"\be\.g\.|for example|\bexample\b|\bstart from the template", re.IGNORECASE)


def frontmatter(path: Path) -> dict:
    return yaml.safe_load(path.read_text().split("---")[1])


def body(path: Path) -> str:
    return path.read_text().split("---", 2)[2]


def test_the_r0_set_lints_clean_as_a_set():
    result = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "lint-cards.py"), str(R0)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout
    assert f"{len(CARDS)} cards, 0 errors, 0 warnings" in result.stdout


def test_ids_are_unique_dependencies_resolve_and_there_is_no_cycle():
    cards = {frontmatter(p)["id"]: frontmatter(p) for p in CARDS}
    assert len(cards) == len(CARDS) >= 10
    for card in cards.values():
        assert set(card["depends_on"]) <= set(cards)
    order: list[str] = []
    pending = dict(cards)
    while pending:  # a topological order exists only without a cycle
        ready = [i for i, c in pending.items() if set(c["depends_on"]) <= set(order)]
        assert ready, f"cycle among {sorted(pending)}"
        order += sorted(ready)
        for i in ready:
            del pending[i]
    assert order[0] == "INFRA-000" and cards["INFRA-000"]["depends_on"] == []


def test_every_card_is_a_small_todo_r0_infra_card_with_two_to_five_criteria():
    for path in CARDS:
        fm = frontmatter(path)
        assert fm["epic"] == "INFRA" and fm["release"] == "R0" and fm["status"] == "todo", path.name
        assert fm["size"] in ("S", "M") and fm["type"] in ("infra", "chore", "spike"), path.name
        assert 2 <= len(re.findall(r"^\s*Scenario:", body(path), re.MULTILINE)) <= 5, path.name
        assert path.name.startswith(fm["id"] + "-")


def test_every_card_applies_known_principles_and_prunes_with_a_reason():
    for path in CARDS:
        fm = frontmatter(path)
        assert fm.get("pipeline"), f"{path.name} lists no PIPE IDs"
        assert set(fm["pipeline"]) <= set(LEVELS), path.name
        notes = body(path).split("## Notes")[1].split("## Open questions")[0]
        assert re.search(r"^- Prune if: .{20,}", notes, re.MULTILINE), f"{path.name} has no 'Prune if:' note"


def test_the_cards_together_cover_the_core_principles_a_new_project_can_act_on():
    applied = {i for p in CARDS for i in frontmatter(p)["pipeline"]}
    for core in ("PIPE-GATE-03", "PIPE-IAC-01", "PIPE-IAC-02", "PIPE-IAC-06", "PIPE-WFSEC-04", "PIPE-DEPLOY-02",
                 "PIPE-REVIEW-03", "PIPE-OBS-02", "PIPE-MAIN-01"):
        assert core in applied, core
    assert {"PIPE-MAIN-02", "PIPE-OBS-03", "PIPE-DEPLOY-01", "PIPE-GATE-01", "PIPE-GATE-02"} <= applied


@pytest.mark.parametrize("path", CARDS, ids=lambda p: p.name)
def test_wording_is_stack_neutral(path):
    text = path.read_text()
    assert not NEVER.search(text)
    for number, line in enumerate(text.splitlines(), 1):
        if VENDORS.search(line):
            assert EXAMPLE_LINE.search(line), f"{path.name}:{number} names a vendor or tool outside an example: {line.strip()}"


def test_the_first_card_is_the_stack_adr_the_others_refer_to():
    assert "docs/adr/0001" in (R0 / "INFRA-000-record-the-stack-and-hosting-decision.md").read_text()
    others = [p for p in CARDS if not p.name.startswith("INFRA-000")]
    assert sum("ADR 0001" in p.read_text() for p in others) >= 3


def test_lessons_from_the_project_these_were_generalized_from_are_baked_in():
    text = {p.name.split("-")[1]: p.read_text() for p in CARDS}
    assert "CI credential" in text["005"] and "No changes" in text["005"]            # no false drift in the CI plan
    assert "fails closed" in text["007"] and "no database connection string is set" in text["007"]  # previews without a database
    assert "PENDING-PLATFORM" in text["004"] and "one line" in text["004"]           # proof after merge; one line per finding
    assert "UNVERIFIED" in text["008"] and "throwaway" in text["008"]                # prove the failure path on staging
    assert "regression test" in text["010"] and "regression test" in text["001"]     # a rule proven by hand is lost
