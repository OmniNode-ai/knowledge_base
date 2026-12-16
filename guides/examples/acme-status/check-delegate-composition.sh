#!/usr/bin/env bash
# Build the wheel, install it next to omninode-onex in a fresh environment, and run the
# status-gated delegation from a directory that is not the source directory, with a scratch
# home so nothing touches the real settings. Three runs: healthy, down, unreachable.
# Needs local ports 8765 and 8766 free, and stops with a message if either is not.
set -euo pipefail

source_dir="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
status_pid=""
model_pid=""
cleanup() {
    for pid in "$status_pid" "$model_pid"; do
        if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; fi
    done
    rm -rf "$work"
}
trap cleanup EXIT
# The runs below keep their logs in files that cleanup deletes, so show them when a step fails.
show_logs() {
    echo "check-delegate-composition: a step failed. The end of each log:" >&2
    for log in "$work"/elsewhere/*.err; do
        if [ -f "$log" ]; then
            echo "== $(basename "$log")" >&2
            tail -n 15 "$log" >&2
        fi
    done
}
trap show_logs ERR

uv build --wheel --out-dir "$work/dist" "$source_dir"
"$source_dir/install-wheel.sh" "$work/venv" "$(ls "$work"/dist/acme_status-*.whl)"
export PATH="$work/venv/bin:$PATH"

mkdir "$work/elsewhere"
cd "$work/elsewhere"
demo_home="$work/demo-home"
mkdir -p "$demo_home/.omninode/delegation"
cp "$source_dir/stand-in-model-overrides.txt" "$demo_home/.omninode/delegation/bifrost_overrides.yaml"
# Run one command with nothing from the caller's shell except PATH, plus the demo's home and status
# address. Settings exported there, such as model routes or a broker address, must not reach
# delegation. Step 8 of the guide defines the same function.
# The newest omninode-onex release refuses every `onex` command except a short list until someone is
# signed in, and this check signs in nowhere. In the early-warning run (ACME_LATEST=1) put an `onex`
# in front on PATH that runs the same command line through the CLI the launcher hands over to, so the
# check still exercises the newest release's delegation and node commands.
if [ "${ACME_LATEST:-}" = "1" ]; then
    mkdir "$work/shim"
    printf '#!/usr/bin/env bash\nexec "%s/venv/bin/python" -m omnibase_core.cli.cli_commands "$@"\n' "$work" > "$work/shim/onex"
    chmod +x "$work/shim/onex"
    export PATH="$work/shim:$PATH"
fi
demo() { env -i PATH="$PATH" HOME="$demo_home" ACME_STATUS_URL=http://127.0.0.1:8765 "$@"; }

# Anything already listening on a port would answer in place of the wheel's own stand-in.
for port in 8765 8766; do
    if python -c "import socket, sys; sys.exit(socket.socket().connect_ex(('127.0.0.1', $port)))" 2>/dev/null; then
        echo "check-delegate-composition: port $port is in use. Stop the program that holds it and run this again." >&2
        exit 1
    fi
done
python -m acme_status.local_status_service 8765 &
status_pid=$!
python -m acme_status.local_model_service 8766 &
model_pid=$!
for port in 8765 8766; do
    for _ in $(seq 1 50); do
        if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$port/status/billing')" 2>/dev/null; then break; fi
        sleep 0.1
    done
done
for pid in "$status_pid" "$model_pid"; do
    if ! kill -0 "$pid" 2>/dev/null; then
        echo "check-delegate-composition: a stand-in did not start." >&2
        exit 1
    fi
done

# The existing workflow, alone.
demo onex delegate "say hello in one word" 2>delegate.err | tee delegate.out
grep -qx "Hello" delegate.out

# The same workflow behind the status check.
echo '{"service": "billing", "prompt": "say hello in one word"}' > healthy.json
demo onex node gated_delegate --input healthy.json 2>healthy.err
cp .onex_state/workflow_result.json healthy-result.json
echo '{"service": "checkout", "prompt": "say hello in one word"}' > down.json
demo onex node gated_delegate --input down.json 2>down.err
cp .onex_state/workflow_result.json down-result.json

# A failed check: nothing answers at the status address.
kill "$status_pid"
wait "$status_pid" 2>/dev/null || true
status_pid=""
# This run is meant to fail, so its exit code is kept and the failure does not stop the script.
unreachable_exit=0
demo onex node gated_delegate --input healthy.json >unreachable.out 2>unreachable.err || unreachable_exit=$?

python - "$unreachable_exit" <<'PY'
import json
import sys

healthy = json.load(open("healthy-result.json"))["handler_result"]
assert healthy == {
    "service": "billing", "healthy": True, "detail": "",
    "delegated": True, "answer": "Hello", "model": "stand-in-model",
}, healthy
down = json.load(open("down-result.json"))["handler_result"]
assert down == {
    "service": "checkout", "healthy": False, "detail": "database unreachable",
    "delegated": False, "answer": "", "model": "",
}, down
assert sys.argv[1] == "1", f"a failed check must exit 1, got {sys.argv[1]}"
print("gated delegation passed: healthy delegates, down stops, unreachable fails")
PY
