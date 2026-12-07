#!/usr/bin/env bash
# Build the wheel, install it next to omninode-onex in a fresh environment, and run the
# status-gated delegation from a directory that is not the source directory, with a scratch
# home so nothing touches the real settings. Three runs: healthy, down, unreachable.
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

uv build --wheel --out-dir "$work/dist" "$source_dir"
uv venv --python 3.12 "$work/venv"
uv pip install --python "$work/venv/bin/python" "$work"/dist/acme_status-*.whl omninode-onex
export PATH="$work/venv/bin:$PATH"

mkdir "$work/elsewhere"
cd "$work/elsewhere"
export HOME="$work/scratch-home"
mkdir -p "$HOME"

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

mkdir -p "$HOME/.omninode/delegation"
cp "$source_dir/stand-in-model-overrides.txt" "$HOME/.omninode/delegation/bifrost_overrides.yaml"

# The existing workflow, alone.
onex delegate "say hello in one word" 2>delegate.err | tee delegate.out
grep -qx "Hello" delegate.out

# The same workflow behind the status check.
export ACME_STATUS_URL=http://127.0.0.1:8765
echo '{"service": "billing", "prompt": "say hello in one word"}' > healthy.json
onex node gated_delegate --input healthy.json 2>healthy.err
cp .onex_state/workflow_result.json healthy-result.json
echo '{"service": "checkout", "prompt": "say hello in one word"}' > down.json
onex node gated_delegate --input down.json 2>down.err
cp .onex_state/workflow_result.json down-result.json

# A failed check: nothing answers at the status address.
kill "$status_pid"
wait "$status_pid" 2>/dev/null || true
status_pid=""
set +e
onex node gated_delegate --input healthy.json >unreachable.out 2>unreachable.err
unreachable_exit=$?
set -e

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
