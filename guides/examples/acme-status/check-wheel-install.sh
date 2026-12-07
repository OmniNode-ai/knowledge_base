#!/usr/bin/env bash
# Build the wheel, install that wheel next to omninode-onex in a fresh environment,
# and run the billing check from a directory that is not the source directory.
set -euo pipefail

source_dir="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
port=8765
service_pid=""
cleanup() {
    if [ -n "$service_pid" ]; then kill "$service_pid" 2>/dev/null || true; fi
    rm -rf "$work"
}
trap cleanup EXIT

uv build --wheel --out-dir "$work/dist" "$source_dir"
uv venv --python 3.12 "$work/venv"
uv pip install --python "$work/venv/bin/python" "$work"/dist/acme_status-*.whl omninode-onex

mkdir "$work/elsewhere"
cd "$work/elsewhere"
"$work/venv/bin/python" -m acme_status.local_status_service "$port" &
service_pid=$!
for _ in $(seq 1 50); do
    if "$work/venv/bin/python" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$port/status/billing')" 2>/dev/null; then break; fi
    sleep 0.1
done

echo '{"service": "billing"}' > input.json
ACME_STATUS_URL="http://127.0.0.1:$port" "$work/venv/bin/onex" node status_check --input input.json
cat .onex_state/workflow_result.json
"$work/venv/bin/python" - <<'PY'
import json
import os

answer = json.load(open(".onex_state/workflow_result.json"))["handler_result"]
assert answer == {"service": "billing", "state": "up", "healthy": True, "detail": ""}, answer
print("billing check passed, run from", os.getcwd())
PY
