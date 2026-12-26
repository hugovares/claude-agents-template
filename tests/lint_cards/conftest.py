import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
LINTER_PATH = REPO_ROOT / "scripts" / "lint-cards.py"


@pytest.fixture(scope="session")
def linter():
    """Import scripts/lint-cards.py (hyphenated name, so not importable directly)."""
    spec = importlib.util.spec_from_file_location("lint_cards", LINTER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["lint_cards"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def fixture_specs(linter, monkeypatch):
    """Feature fixtures say `spec: sample`; the real docs/specs/ is not their business."""
    monkeypatch.setattr(linter, "SPECS_DIR", Path(__file__).resolve().parent / "fixtures" / "specs")
