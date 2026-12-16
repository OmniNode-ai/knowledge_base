"""AC1: the agent quick start is one structured file, and every step names its failure text."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import agent_quickstart as aq  # noqa: E402  (path setup must precede import)

GOOD_STEP = {
    "id": "s1",
    "title": "t",
    "command": "onex --version",
    "expected_output": ["onex version"],
    "failure_text": [{"text": "command not found: onex", "fix": "uv tool update-shell"}],
}


def test_step_without_failure_text_is_refused() -> None:
    """Falsifier: a step lacking its failure text fails."""
    bad = {k: v for k, v in GOOD_STEP.items() if k != "failure_text"}
    assert any("failure_text" in p for p in aq.validate_step(bad))


def test_step_with_empty_failure_text_is_refused() -> None:
    assert aq.validate_step({**GOOD_STEP, "failure_text": []})
    assert aq.validate_step({**GOOD_STEP, "failure_text": [{"text": "", "fix": "x"}]})
    assert aq.validate_step({**GOOD_STEP, "failure_text": [{"text": "x", "fix": ""}]})


def test_step_without_command_or_expected_output_is_refused() -> None:
    assert aq.validate_step({**GOOD_STEP, "command": ""})
    assert aq.validate_step({**GOOD_STEP, "expected_output": []})


def test_complete_step_passes() -> None:
    """Positive control: the validator is not refusing everything."""
    assert aq.validate_step(GOOD_STEP) == []


def test_shipped_file_is_valid_and_has_steps() -> None:
    doc = aq.load()
    assert aq.validate_document(doc) == []
    assert len(doc["steps"]) >= 6


def test_shipped_file_states_who_may_connect_and_beta_status() -> None:
    doc = aq.load()
    text = (doc["who_may_connect"] + doc["status"]).lower()
    assert "beta" in text
    assert "invitation" in text
    assert "not yet open" in text


def test_every_link_is_a_relative_file_that_exists() -> None:
    doc = aq.load()
    root = Path(__file__).resolve().parent.parent.parent
    assert doc["links"]
    for link in doc["links"]:
        assert (root / link["path"]).is_file(), link
