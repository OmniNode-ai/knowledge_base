#!/usr/bin/env bash
# Build the wheel, install that wheel next to omninode-onex in a fresh environment,
# and run the billing check from a directory that is not the source directory.
# Needs local port 8765 free, and stops with a message if it is not.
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
"$source_dir/install-wheel.sh" "$work/venv" "$(ls "$work"/dist/acme_status-*.whl)"

mkdir "$work/elsewhere"
cd "$work/elsewhere"
# Anything already listening on the port would answer in place of the wheel's own service.
if "$work/venv/bin/python" -c "import socket, sys; sys.exit(socket.socket().connect_ex(('127.0.0.1', $port)))" 2>/dev/null; then
    echo "check-wheel-install: port $port is in use. Stop the program that holds it and run this again." >&2
    exit 1
fi
"$work/venv/bin/python" -m acme_status.local_status_service "$port" &
service_pid=$!
for _ in $(seq 1 50); do
    if "$work/venv/bin/python" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$port/status/billing')" 2>/dev/null; then break; fi
    sleep 0.1
done
if ! kill -0 "$service_pid" 2>/dev/null; then
    echo "check-wheel-install: the status service did not start on port $port." >&2
    exit 1
fi

echo '{"service": "billing"}' > input.json
# The newest omninode-onex puts a sign-in check in front of the `onex` command, and a runner has no
# account to sign in to. For the early-warning run (ACME_LATEST=1) the command goes to the cli
# module that `onex` hands over to, which has no sign-in check and runs the same commands. The
# pinned run keeps the `onex` command the guides show.
onex_cmd=("$work/venv/bin/onex")
if [ "${ACME_LATEST:-}" = "1" ]; then onex_cmd=("$work/venv/bin/python" -m omnibase_core.cli.cli_commands); fi
ACME_STATUS_URL="http://127.0.0.1:$port" "${onex_cmd[@]}" node status_check --input input.json
cat .onex_state/workflow_result.json
echo
"$work/venv/bin/python" - <<'PY'
import json
import os

answer = json.load(open(".onex_state/workflow_result.json"))["handler_result"]
assert answer == {"service": "billing", "state": "up", "healthy": True, "detail": ""}, answer
print("billing check passed, run from", os.getcwd())
PY
