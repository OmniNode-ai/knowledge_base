#!/usr/bin/env python3
"""Hold every published ``uv tool install`` line to the one that puts ``onex`` on PATH.

The ``onex`` command comes from one package, ``omninode-onex``. ``omnibase-core`` stopped
declaring the launcher at 0.47.85 and ``omnimarket`` never did, so a tool install of either
one succeeds, links the ``onex-*`` and ``check-*`` launchers and leaves no ``onex``: the
next command, ``onex cloud --help``, exits 127 (found by a clean-machine install
on a clean machine).

The rule, per ``uv tool install`` command found in a tracked text file:

  * it MUST be ``CANONICAL_LINE``, character for character; or
  * it MUST be ``SOURCE_BUILD_LINE`` in ``SOURCE_BUILD_GUIDE``, the one guide that documents the
    Intel Mac path, which builds ``cryptography`` from source and so cannot pass ``--no-build``.

A ``uv tool install`` of some other tool (``pre-commit``) is not an install line for ``onex``
and is left alone. ``uv pip install omninode-onex`` into a project venv is a different, documented
route and is not matched.

Exit code is 0 with no violations, 1 otherwise. Runs as a CI step over the whole tree.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CANONICAL_LINE = "uv tool install --python 3.12 --no-build omninode-onex"
# Derived, so this file never carries the source-build line as a literal the checker would flag.
SOURCE_BUILD_LINE = CANONICAL_LINE.replace(" --no-build", "")
SOURCE_BUILD_GUIDE = "guides/supported-platforms.md"

# Packages a reader might install as the tool in the hope of getting `onex`. A tool install of
# any other package (a linter, a formatter) is outside this checker.
ONEX_PACKAGES = ("omninode-onex", "omnibase-core", "omnibase_core", "omnimarket")

_SUFFIXES = {".md", ".sh", ".yml", ".yaml", ".txt", ".html", ".py", ".json"}

# One command: `uv tool install` up to the end of the line, a pipe, `&&`, `;`, a closing
# backtick or a closing quote/paren that ends an inline mention.
_COMMAND = re.compile(r"uv tool install\b[^\n`|&;)>\"]*")


@dataclass(frozen=True)
class Violation:
    file: str
    line_number: int
    rule: str
    line: str


def check_text(relpath: str, text: str) -> list[Violation]:
    violations: list[Violation] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for match in _COMMAND.finditer(line):
            command = " ".join(match.group(0).split())
            if not any(name in command for name in ONEX_PACKAGES):
                continue
            if command == CANONICAL_LINE:
                continue
            if command == SOURCE_BUILD_LINE and relpath == SOURCE_BUILD_GUIDE:
                continue
            violations.append(
                Violation(
                    file=relpath,
                    line_number=line_number,
                    rule="not-the-install-line",
                    line=command,
                )
            )
    return violations


def _tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=root, check=True, capture_output=True, text=True).stdout
    return [p for p in out.splitlines() if Path(p).suffix in _SUFFIXES]


def find_violations(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for relpath in _tracked_files(root):
        path = root / relpath
        if not path.is_file():
            continue
        violations.extend(check_text(relpath, path.read_text(errors="replace")))
    return violations


def main() -> int:
    violations = find_violations(Path.cwd())
    for v in violations:
        print(f"{v.file}:{v.line_number}: {v.rule}: {v.line}")
    if violations:
        print(
            f"\n{len(violations)} install line(s) are not `{CANONICAL_LINE}`. Only omninode-onex puts `onex` on PATH.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
