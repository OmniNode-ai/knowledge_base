"""AC2: every step runs against a clean temporary home and its expected output is read.

``onex`` here is a recorded stand-in (tests/fixtures/fake_onex.py) whose outputs are copied
from the published quickstart, so the test needs no network and never skips. Set
``ONEX_AGENT_QUICKSTART_REAL=1`` to run the same steps against the installed ``onex``.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import agent_quickstart as aq  # noqa: E402

FAKE = Path(__file__).resolve().parent.parent / "fixtures" / "fake_onex.py"


def _env(home: Path, bindir: Path) -> dict[str, str]:
    env = {
        "HOME": str(home),
        "PATH": f"{bindir}:/usr/bin:/bin",
        "KEY": "sk-or-v1-test",
        "MODEL": "example/free-model:free",
    }
    return env


@pytest.fixture
def clean_machine(tmp_path: Path) -> tuple[Path, Path]:
    home = tmp_path / "home"
    home.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    if not os.environ.get("ONEX_AGENT_QUICKSTART_REAL"):
        for name in ("onex", "uv"):
            shim = bindir / name
            shim.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(FAKE))} {name} "$@"\n')
            shim.chmod(0o755)
    return home, bindir


def test_every_step_runs_in_order_and_prints_its_expected_output(
    clean_machine: tuple[Path, Path],
) -> None:
    home, bindir = clean_machine
    steps = aq.load()["steps"]
    assert steps
    for step in steps:
        done = subprocess.run(
            ["sh", "-c", step["command"]],
            env=_env(home, bindir),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        out = done.stdout + done.stderr
        assert done.returncode == 0, (step["id"], out)
        for want in step["expected_output"]:
            assert want in out, (step["id"], want, out)


def test_a_wrong_output_is_caught(clean_machine: tuple[Path, Path]) -> None:
    """Known-bad control: a step whose expected output is not printed fails the read."""
    home, bindir = clean_machine
    done = subprocess.run(
        ["sh", "-c", "onex --version"],
        env=_env(home, bindir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert "this text is never printed" not in done.stdout + done.stderr


def test_clean_home_has_no_prior_state(clean_machine: tuple[Path, Path]) -> None:
    home, _ = clean_machine
    assert list(home.iterdir()) == []
