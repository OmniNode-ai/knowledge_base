"""Recorded stand-in for ``uv`` and ``onex`` used by the agent quick start harness.

Outputs are copied from the published delegation quickstart (omninode-onex 0.0.3). The state
lives under $HOME so a clean temporary home starts with nothing.
"""

import sys
from pathlib import Path

home = Path.home()
tool, args = sys.argv[1], sys.argv[2:]
marker = home / ".omninode" / "tenant"
key = home / ".omninode" / "keys"
run = home / ".onex_state" / "runs" / "run1"

if tool == "uv" and args[:2] == ["tool", "install"]:
    print("Installed 1 executable: onex")
elif tool == "onex" and args == ["--version"]:
    print("onex version 0.0.3")
elif tool == "onex" and args == ["local", "init"]:
    marker.parent.mkdir(parents=True, exist_ok=True)
    again = marker.exists()
    marker.write_text("t")
    print(
        "local deployment tenant identity (already present)" if again else "local deployment tenant identity (minted)"
    )
    print("tenant_id: 00000000-0000-0000-0000-000000000001")
elif tool == "onex" and args[:2] == ["secret", "set"]:
    sys.stdin.read()
    key.write_text("k")
    print(f"Stored {args[2]} in {key}")
    print("Registered it as your openrouter route key: cred_localinstall_openrouter_ab12")
    print("Model: example/free-model:free")
elif tool == "onex" and args[:1] == ["delegate"]:
    if not key.exists():
        print("No model answered: no model is set up. Add one with: onex models add <provider>.")
        sys.exit(1)
    run.mkdir(parents=True, exist_ok=True)
    (run / "result.txt").write_text("Hello\n")
    (run / "receipt.json").write_text('{"status": "success", "model": "example/free-model:free"}\n')
    print("Hello")
    print("onex delegate: model example/free-model:free, 6.2 s, cost $0.00", file=sys.stderr)
elif tool == "onex" and args[:1] == ["metering"]:
    print("runs: 1")
else:
    print(f"unexpected call: {tool} {args}", file=sys.stderr)
    sys.exit(2)
