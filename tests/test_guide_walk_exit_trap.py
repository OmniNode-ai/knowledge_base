"""The guide walk's exit trap keeps the walk's exit code and stops what a failed walk left running.

``scripts/guide_walk.py`` runs each guide as one shell script behind an exit trap. A clean walk has
stopped its own stand-ins, so the trap finds no job to stop, and that must still exit 0. A failed
walk must keep its exit code, name the guide line and stop the stand-ins it started.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "guide_walk", Path(__file__).resolve().parent.parent / "scripts" / "guide_walk.py"
)
assert _SPEC is not None and _SPEC.loader is not None
guide_walk = importlib.util.module_from_spec(_SPEC)
# The module defines a dataclass, which looks its own module up by name while the class is built.
sys.modules["guide_walk"] = guide_walk
_SPEC.loader.exec_module(guide_walk)


def _bash(script: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", guide_walk._wrap(script)], cwd=cwd, check=False, capture_output=True, text=True
    )


def _is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_a_clean_walk_with_no_job_left_exits_zero(tmp_path: Path) -> None:
    result = _bash("set -eo pipefail\nWALK_AT='page.md:1'\ntrue\n", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "guide walk failed" not in result.stderr


def test_a_clean_walk_that_stopped_its_own_job_exits_zero(tmp_path: Path) -> None:
    stop_own_job = 'sleep 30 &\npid=$!\nkill "$pid"\nwait "$pid" 2>/dev/null || true\n'
    result = _bash("set -eo pipefail\nWALK_AT='page.md:1'\n" + stop_own_job, tmp_path)
    assert result.returncode == 0, result.stderr


def test_a_failed_walk_keeps_its_exit_code_names_the_line_and_stops_its_job(tmp_path: Path) -> None:
    script = "set -eo pipefail\nWALK_AT='page.md:7'\nsleep 30 &\necho $! > job.pid\n(exit 3)\n"
    result = _bash(script, tmp_path)
    assert result.returncode == 3
    assert "guide walk failed at page.md:7" in result.stderr
    pid = int((tmp_path / "job.pid").read_text())
    deadline = time.monotonic() + 5
    while _is_running(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _is_running(pid), "the walk left its background job running"
