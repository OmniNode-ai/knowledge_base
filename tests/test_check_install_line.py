"""Tests for scripts/check_install_line.py.

The ``onex`` command comes from one package, ``omninode-onex``. ``omnibase-core`` stopped
declaring it at 0.47.85 and ``omnimarket`` never did, so a tool install of either leaves
the tool bin with ``onex-*`` and ``check-*`` launchers and no ``onex`` (exit 127 on
``onex cloud --help``). The checker holds every published ``uv tool install`` line to the
one line that works.

Both directions are proven on synthetic text, so a checker that returned nothing would
fail the second group. The last test runs the checker over this repository.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import check_install_line as checker  # noqa: E402  (path setup must precede import)

REPO_ROOT = Path(__file__).resolve().parent.parent

# Built from parts so this file never carries a non-canonical install line as a literal.
TOOL_INSTALL = "uv tool " + "install"
STALE_CANARY = f"{TOOL_INSTALL} --python 3.12 --upgrade --with omnimarket omnibase-core"


def test_canonical_line_passes() -> None:
    """Positive control, pass direction."""
    assert checker.check_text("guides/x.md", f"```bash\n{checker.CANONICAL_LINE}\n```\n") == []


def test_tool_install_of_core_with_omnimarket_is_flagged() -> None:
    """Positive control, fail direction: this is the line that left no onex on PATH."""
    violations = checker.check_text("guides/x.md", f"```bash\n{STALE_CANARY}\n```\n")
    assert [v.rule for v in violations] == ["not-the-install-line"]


def test_tool_install_of_omnimarket_alone_is_flagged() -> None:
    violations = checker.check_text("scripts/x.sh", f"{TOOL_INSTALL} omnimarket >/dev/null\n")
    assert [v.rule for v in violations] == ["not-the-install-line"]


def test_canonical_line_with_a_different_flag_set_is_flagged() -> None:
    for line in (
        f"{TOOL_INSTALL} omninode-onex@latest",
        f"{TOOL_INSTALL} --python 3.12 --no-build omninode-onex@latest",
        f"{TOOL_INSTALL} --python 3.12 --upgrade omninode-onex",
        f"{TOOL_INSTALL} omninode-onex",
    ):
        assert [v.rule for v in checker.check_text("guides/x.md", line + "\n")] == ["not-the-install-line"], line


def test_the_source_build_line_is_allowed_only_where_it_is_documented() -> None:
    line = f"```bash\n{checker.SOURCE_BUILD_LINE}\n```\n"
    assert checker.check_text(checker.SOURCE_BUILD_GUIDE, line) == []
    assert [v.rule for v in checker.check_text("guides/x.md", line)] == ["not-the-install-line"]


def test_other_tools_and_pip_into_a_venv_are_not_install_lines() -> None:
    text = f"{TOOL_INSTALL} pre-commit\nuv pip install omninode-onex\nuv tool upgrade omninode-onex\n"
    assert checker.check_text("guides/x.md", text) == []


def test_repository_uses_one_install_line() -> None:
    assert checker.find_violations(REPO_ROOT) == []
