#!/usr/bin/env bash
# Usage: install-wheel.sh <venv-dir> <wheel>
# Install the built wheel next to omninode-onex in a fresh environment.
#   default             the tested combination, from tested-versions.txt
#   ACME_LATEST=1       the newest omninode-onex, the wheel's own pins set aside (early warning)
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
venv="$1"
wheel="$2"

uv venv --python 3.12 "$venv"
if [ "${ACME_LATEST:-}" = "1" ]; then
    uv pip install --python "$venv/bin/python" omninode-onex
    uv pip install --python "$venv/bin/python" --no-deps "$wheel"
else
    onex_pin="$(grep '^omninode-onex==' "$here/tested-versions.txt")"
    uv pip install --python "$venv/bin/python" "$wheel" "$onex_pin"
fi
