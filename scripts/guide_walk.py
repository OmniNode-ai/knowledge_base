"""Build the extension example from the guides, in an empty directory, the way a reader does.

Usage:
    python scripts/guide_walk.py WORKDIR

WORKDIR must be empty or absent. The walk takes the two extension guides in order. In each one it
takes every ``File:`` code block and every ``bash`` code block, in page order, and runs them in one
shell. A ``File:`` block becomes a file written into the shell's *current* directory, so a guide
that forgets a ``cd`` writes the file in the wrong place and a later command fails on it. The
second guide starts a new shell inside ``WORKDIR/acme``, like a reader who opens a new terminal.

A comment on the line before a code block steers the walk. The comment does not show on the page.

    <!-- walk: background -->        the block is one command; run it in the background
    <!-- walk: before: COMMAND -->    run this command first (a stand-in for pressing Ctrl-C, or for
                                      something the reader brings, such as their own service)
    <!-- walk: wait-port 8765 ... --> then wait until these local ports accept a connection
    <!-- walk: after: COMMAND -->     run this command after the block
    <!-- walk: expect-exit N -->      the block's last command must exit with N
    <!-- walk: skip -->               do not run the block

With several ``before:`` or ``after:`` comments on one block, the one nearest the block runs first.

Job numbers such as ``kill %1`` are rewritten to the process ids the walk recorded, so the page can
keep the text a reader types in an interactive terminal.

Each ``File:`` block must also equal the file it links to. The check also fails when a guide names
an ``omninode-onex`` version other than the one in ``tested-versions.txt``.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDES = ROOT / "guides"
EXAMPLE = GUIDES / "examples" / "acme-status"
FIRST = GUIDES / "build-an-extension-effect-node.md"
SECOND = GUIDES / "run-a-status-check-before-delegating.md"

_FENCE = re.compile(r"^```(?P<lang>[A-Za-z]*)\n(?P<body>.*?)\n```$", re.MULTILINE | re.DOTALL)
_FILE = re.compile(r"^File: \[`(?P<path>[^`]+)`\]\((?P<link>[^)]+)\)$")
_MARK = re.compile(r"^<!-- walk: (?P<directive>.+?) -->$")
_JOB = re.compile(r"%(\d+)")
STAGES = {"stages/connect-pyproject.toml"}


@dataclass
class _Walk:
    lines: list[str] = field(default_factory=list)
    slots: dict[int, int] = field(default_factory=dict)  # job number -> serial of its process id
    serial: int = 0
    files: int = 0
    commands: int = 0

    def emit(self, text: str) -> None:
        self.lines.append(text)

    def command_line(self, line: str) -> str:
        """Rewrite job numbers and record the process id of a background command."""

        def pid(match: re.Match[str]) -> str:
            number = int(match.group(1))
            if number not in self.slots:
                raise SystemExit(f"guide walk: '%{number}' names a job that is not running: {line}")
            return f"$WALK_PID_{self.slots.pop(number)}"

        rewritten = _JOB.sub(pid, line) if "kill" in line else line
        if rewritten.rstrip().endswith("&") and not rewritten.rstrip().endswith("&&"):
            self.serial += 1
            number = next(n for n in range(1, 99) if n not in self.slots)
            self.slots[number] = self.serial
            return f"{rewritten}\nWALK_PID_{self.serial}=$!"
        return rewritten


def _guide_blocks(guide: Path) -> list[tuple[int, str, str, dict[str, list[str]], tuple[str, str] | None]]:
    """(line number, language, body, directives, file target) for every code block."""
    text = guide.read_text(encoding="utf-8")
    out = []
    for match in _FENCE.finditer(text):
        before = text[: match.start()].rstrip("\n").split("\n")
        directives: dict[str, list[str]] = {}
        target: tuple[str, str] | None = None
        index = len(before) - 1
        while index >= 0 and (not before[index].strip() or _MARK.match(before[index])):
            mark = _MARK.match(before[index])
            if mark:
                name, _, rest = mark["directive"].partition(" ")
                name = name.removesuffix(":")
                value = mark["directive"].removeprefix(f"{name}:") if name in ("before", "after") else rest
                directives.setdefault(name, []).append(value.strip())
            index -= 1
        if index >= 0:
            file_line = _FILE.match(before[index])
            if file_line:
                target = (file_line["path"], file_line["link"])
            elif before[index].startswith("Add to:"):
                raise SystemExit(f"{guide.name}: 'Add to:' blocks cannot be walked; give the whole file")
        line_number = text[: match.start()].count("\n") + 1
        out.append((line_number, match["lang"], match["body"], directives, target))
    return out


def _script(guide: Path, walk: _Walk) -> str:
    walk.lines.clear()
    walk.emit("set -eo pipefail")
    for number, lang, body, directives, target in _guide_blocks(guide):
        walk.emit(f"WALK_AT='{guide.name}:{number}'")
        if target is not None:
            path, link = target
            source = GUIDES / link
            if source.read_text(encoding="utf-8") != body + "\n":
                raise SystemExit(f"{guide.name}:{number}: block for {path} differs from {link}")
            walk.files += 1
            walk.emit(f"mkdir -p \"$(dirname '{path}')\"")
            walk.emit(f"cat > '{path}' <<'WALK_EOF_{number}'\n{body}\nWALK_EOF_{number}")
            continue
        if lang != "bash" or "skip" in directives:
            continue
        # A before: command may start what wait-port then waits for.
        for command in directives.get("before", []):
            walk.emit(walk.command_line(command))
        for ports in directives.get("wait-port", []):
            for port in ports.split():
                walk.emit(
                    f'python3 -c "import socket,time\n'
                    f"for _ in range(100):\n"
                    f"    try:\n"
                    f"        socket.create_connection(('127.0.0.1', {int(port)}), 0.2).close(); break\n"
                    f"    except OSError:\n"
                    f"        time.sleep(0.1)\n"
                    f"else:\n"
                    f"    raise SystemExit('nothing listens on port {int(port)}')\""
                )
        block = body
        if "background" in directives:
            block = body.rstrip() + " &"
        expected = directives.get("expect-exit")
        if expected:
            walk.emit("set +e")
        for line in block.split("\n"):
            walk.emit(walk.command_line(line))
            walk.commands += 1
        if expected:
            code = int(expected[0])
            walk.emit("WALK_RC=$?\nset -e")
            walk.emit(f'[ "$WALK_RC" -eq {code} ] || {{ echo "expected exit {code}, got $WALK_RC"; false; }}')
        for command in directives.get("after", []):
            walk.emit(walk.command_line(command))
    return "\n".join(walk.lines) + "\n"


def _check_versions() -> None:
    pinned = {
        line.split("==")[0]: line.split("==")[1]
        for line in (EXAMPLE / "tested-versions.txt").read_text(encoding="utf-8").split()
        if "==" in line
    }
    for guide in (FIRST, SECOND):
        for match in re.finditer(r"\b(omninode-onex|pytest)==([\w.]+)", guide.read_text(encoding="utf-8")):
            if pinned[match[1]] != match[2]:
                says = pinned[match[1]]
                raise SystemExit(f"{guide.name}: {match[1]}=={match[2]} but tested-versions.txt says {says}")


def _wrap(script: str) -> str:
    """Put the exit trap in front of a walk script.

    A failing step names its guide line through WALK_AT. The trap also stops any stand-in a failed
    walk left running, so the next walk on the same machine does not find its ports taken. A clean
    walk has no job left, and ``kill`` with nothing to stop must not turn its exit code into a failure.
    """
    return (
        'trap \'rc=$?; [ $rc -eq 0 ] || echo "guide walk failed at $WALK_AT" >&2; '
        f"kill $(jobs -p) 2>/dev/null || true; exit $rc' EXIT\n{script}"
    )


def _run(script: str, cwd: Path, label: str) -> None:
    print(f"== {label}: {cwd}", flush=True)
    result = subprocess.run(["bash", "-c", _wrap(script)], cwd=cwd, check=False)
    if result.returncode != 0:
        raise SystemExit(f"guide walk: {label} failed with exit {result.returncode}")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 64
    work = Path(argv[1]).resolve()
    if work.exists() and any(work.iterdir()):
        print(f"guide walk: {work} is not empty", file=sys.stderr)
        return 64
    work.mkdir(parents=True, exist_ok=True)
    _check_versions()
    walk = _Walk()
    first = _script(FIRST, walk)
    first_counts = (walk.files, walk.commands)
    _run(first, work, "first guide, in an empty directory")
    # A reader who finished the first guide opens a new terminal in the acme directory.
    walk = _Walk()
    second = _script(SECOND, walk)
    _run(second, work / "acme", "second guide, in a new terminal in acme")
    print(
        f"guide walk passed: first guide {first_counts[0]} files and {first_counts[1]} commands, "
        f"second guide {walk.files} files and {walk.commands} commands"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
