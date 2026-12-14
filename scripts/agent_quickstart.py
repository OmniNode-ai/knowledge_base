"""Load and validate the agent quick start (config/agent-quickstart.yaml).

The file lists each first-run step with the command, the expected output and the failure
text, so an agent can follow it without reading prose. A step missing any of the three is a
problem the validator reports.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
QUICKSTART_PATH = ROOT / "config" / "agent-quickstart.yaml"


def load(path: Path = QUICKSTART_PATH) -> dict[str, Any]:
    """Parse the quick start file."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_step(step: dict[str, Any]) -> list[str]:
    """Return the problems with one step; empty when it is complete."""
    sid = step.get("id", "<no id>")
    problems: list[str] = []
    if not _nonempty_str(step.get("id")):
        problems.append("step has no id")
    if not _nonempty_str(step.get("command")):
        problems.append(f"{sid}: command missing")
    expected = step.get("expected_output")
    if not isinstance(expected, list) or not expected or not all(_nonempty_str(e) for e in expected):
        problems.append(f"{sid}: expected_output missing or empty")
    failures = step.get("failure_text")
    if not isinstance(failures, list) or not failures:
        problems.append(f"{sid}: failure_text missing")
    else:
        for item in failures:
            if not (isinstance(item, dict) and _nonempty_str(item.get("text")) and _nonempty_str(item.get("fix"))):
                problems.append(f"{sid}: failure_text entry needs non-empty text and fix")
    return problems


def validate_document(doc: dict[str, Any]) -> list[str]:
    """Return every problem in the whole file."""
    problems: list[str] = []
    for key in ("status", "who_may_connect"):
        if not _nonempty_str(doc.get(key)):
            problems.append(f"{key} missing")
    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps:
        return [*problems, "steps missing"]
    for step in steps:
        problems.extend(validate_step(step))
    return problems
