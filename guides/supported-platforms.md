---
type: guide
status: current
date: "2026-12-25"
title: "Supported Platforms"
topics: [install, platforms, macos, intel, quickstart]
refs: []
---

# Supported Platforms

Where the `onex` command-line tool installs, and how. The install path depends on your
computer, not on which quickstart you follow.

| Platform | How it installs | Prebuilt wheels |
|----------|-----------------|-----------------|
| macOS on Apple Silicon (M1 and newer) | `uv tool install`, nothing extra | Yes |
| Linux, x86_64 | `uv tool install`, nothing extra | Yes |
| Linux, arm64 | `uv tool install`, nothing extra | Yes |
| macOS on Intel | **Not supported yet**: run the Linux install inside a container, see the section below | No |
| Windows | Not tested | Not applicable |

"Prebuilt wheels" matters because one required dependency, `cryptography` (version 50 or newer,
held there on purpose to stay ahead of published security advisories), ships no macOS x86_64
wheel. The install line does not compile packages from source (`--no-build`), so on an Intel
Mac it stops before installing anything.

Check which machine you have: `uname -sm` prints `Darwin arm64` on Apple Silicon and
`Darwin x86_64` on Intel. If it prints `x86_64` on a Mac you know is Apple Silicon, your
terminal is running under Rosetta; open a native terminal instead, and the wheels install
normally.

## Intel macOS: not supported yet

The `onex` tool does not install on an Intel Mac yet. To use it there, run the install inside a
Linux container: the steps are the same as on Linux, starting with the prerequisites in the
[quickstart](onex-plugin-quickstart.md).

The `install.sh` installer detects an Intel Mac before it clones or installs anything. It names
the supported platforms and the container alternative, and stops.

## How each path was checked

Linux x86_64: the install line was run on a clean Linux machine with `omninode-onex` 0.0.2 on
2026-12-04. macOS on Apple Silicon and Linux arm64 have not yet been run with `omninode-onex`.
Intel macOS is not checked, because it is not supported yet.
