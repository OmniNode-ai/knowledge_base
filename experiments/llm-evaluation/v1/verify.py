"""Verify the versioned distribution and replay its offline calculations."""

from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CHECKS = ["oracle/regrade.py", "coding/check_coding.py"]


def main():
    if sys.version_info < (3, 12):
        raise SystemExit("Python 3.12 or newer required")
    manifest = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    names = set()
    for entry in manifest:
        expected, name = entry.split("  ", 1)
        path = ROOT / name
        if (
            name in names
            or path.resolve() != path
            or not path.is_relative_to(ROOT)
            or ".." in Path(name).parts
        ):
            raise SystemExit("Bad path " + name)
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit("Changed file " + name)
        names.add(name)
    index = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    required = {
        "index.json",
        "verify.py",
        "README.md",
        "expected.txt",
        "LICENSE-DATA.txt",
        "LICENSE-MIT.txt",
        *CHECKS,
    }
    for record in index["studies"]:
        required.update(record["files"])
        required.add(record["guide"])
        if record["checker"] not in CHECKS:
            raise SystemExit("Unexpected checker")
    if names != required:
        raise SystemExit("Manifest does not match the index")
    print("All listed file digests matched.", flush=True)
    for name in CHECKS:
        subprocess.run([sys.executable, "-I", "-B", str(ROOT / name)], check=True)
    print("All offline checks passed.")


if __name__ == "__main__":
    main()
