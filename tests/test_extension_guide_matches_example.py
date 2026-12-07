"""The extension guide's code blocks are the files of ``guides/examples/acme-status``.

The guide tells the reader to create each file with the text in its code block. A block that drifts
from its file means the reader runs something CI never ran. Each block carries a ``File:`` line
that links to the file it reproduces; this test checks the link, the file and the text.
"""

from __future__ import annotations

import re
from pathlib import Path

GUIDES = Path(__file__).resolve().parent.parent / "guides"
GUIDE = GUIDES / "build-an-extension-effect-node.md"
EXAMPLE = GUIDES / "examples" / "acme-status"
LINK_PREFIX = "examples/acme-status/"

# Files the scaffold writes and the reader does not change, plus the example's own helpers.
NOT_IN_THE_GUIDE_AS_BLOCKS = {
    "README.md",
    "check-wheel-install.sh",
    "check-delegate-composition.sh",
    "contracts/.gitkeep",
    "src/acme_status/nodes/status_check/node_status_check_effect.py",
}

_BLOCK = re.compile(
    r"^File: \[`(?P<path>[^`]+)`\]\((?P<link>[^)]+)\)\n\n```[a-z]*\n(?P<body>.*?)\n```$",
    re.MULTILINE | re.DOTALL,
)

# A line the reader adds to a file that an earlier block already created. The block is the added
# text, and the file must hold it unbroken.
_ADD = re.compile(
    r"^Add to: \[`(?P<path>[^`]+)`\]\((?P<link>[^)]+)\)\n\n```[a-z]*\n(?P<body>.*?)\n```$",
    re.MULTILINE | re.DOTALL,
)


def _blocks() -> dict[str, tuple[str, str]]:
    found = {m["path"]: (m["link"], m["body"]) for m in _BLOCK.finditer(GUIDE.read_text(encoding="utf-8"))}
    assert found, "the guide has no 'File:' blocks"
    return found


def _additions() -> list[tuple[str, str, str]]:
    return [(m["path"], m["link"], m["body"]) for m in _ADD.finditer(GUIDE.read_text(encoding="utf-8"))]


def test_every_block_links_to_its_file() -> None:
    for path, (link, _body) in _blocks().items():
        assert link == LINK_PREFIX + path, f"{path}: link is {link}"
        assert (EXAMPLE / path).is_file(), f"{path}: not in {EXAMPLE}"
    for path, link, _body in _additions():
        assert link == LINK_PREFIX + path, f"{path}: link is {link}"
        assert path in _blocks(), f"{path}: an added line needs the block that creates the file"


def test_every_block_is_its_file() -> None:
    added: dict[str, list[str]] = {}
    for path, _link, body in _additions():
        added.setdefault(path, []).append(body + "\n")
    for path, (_link, body) in _blocks().items():
        text = (EXAMPLE / path).read_text(encoding="utf-8")
        for line in added.get(path, []):
            assert line in text, f"{path}: the added text is not in the file: {line!r}"
            text = text.replace(line, "", 1)
        assert text == body + "\n", f"{path}: guide block differs from file"


def test_every_file_the_reader_creates_is_in_the_guide() -> None:
    in_guide = set(_blocks())
    on_disk = {
        p.relative_to(EXAMPLE).as_posix()
        for p in EXAMPLE.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts and ".venv" not in p.parts
    }
    created_by_reader = {p for p in on_disk - NOT_IN_THE_GUIDE_AS_BLOCKS if Path(p).name != "__init__.py"}
    assert created_by_reader <= in_guide, f"files with no block in the guide: {sorted(created_by_reader - in_guide)}"
