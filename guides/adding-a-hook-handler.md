---
type: guide
status: current
date: "2026-08-19"
title: "Adding a Hook Handler"
topics: ["omniclaude", "hooks", "how-to"]
refs: []
---

# Adding a Hook Handler

This guide is for contributors to the full OmniNode Claude Code plugin, `plugins/onex` in the public
`omniclaude` repository. The plugin that `onex@omninode-tools` installs from the public marketplace
is a different one, `plugins/onex-delegate`, which adds `/onex:delegate` and one prompt hook. A hook
added under `plugins/onex` loads only from the repository's development marketplace (step 7).

For what the registered hooks do today, see [Hook Data Flow Architecture](../architecture/hook-data-flow.md).

## How a hook is put together

A hook has three parts: a **registration** in `plugins/onex/hooks/hooks.json` (an event, an
optional tool-name matcher and a command); a **shell script** in `plugins/onex/hooks/scripts/`,
which Claude Code runs with the hook input as JSON on stdin and which finds the plugin's Python,
applies the plugin's switches and runs the module; and a **Python module** in
`plugins/onex/hooks/lib/`, which decides and prints the hook's output, or nothing.

Every registration must also be declared in the hook inventory (step 4), or CI fails. The worked example in this guide is the PostToolUse secret-redaction guard:
`hooks/scripts/post_tool_use_secret_redact_guard.sh` runs `hooks/lib/post_tool_use_secret_redact_guard.py`
after every Bash call and rewrites secret-shaped text in the output before it reaches the transcript.

The hook input uses snake_case keys: `session_id`, `tool_name`, `tool_input`, `tool_response`,
`tool_use_id`, `cwd`, `transcript_path` and so on, depending on the event. The shipped scripts read
the camelCase spelling as a fallback (for example `.session_id // .sessionId`); do the same.
`hooks.json` registers scripts on 30 events; the ones handlers most often use are `PreToolUse`,
`PostToolUse`, `UserPromptSubmit`, `Stop`, `SubagentStop`, `SessionStart` and `SessionEnd`.

## 1. Write the Python module

Keep the decision in a function that takes the parsed input and returns a value, and keep I/O in
`main()`. The guard's entry point (docstring omitted):

```python
def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        _evaluation, replacement = evaluate_and_redact(payload)
        if replacement is not None:
            print(json.dumps(replacement))
    except Exception as exc:  # noqa: BLE001 - hook must never crash
        print(f"[post_tool_use_secret_redact_guard] error: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised by the shell wrapper
    raise SystemExit(main())
```

`evaluate_and_redact(payload)` returns a typed verdict and, only when something was redacted, the
exact output to print. The output follows Claude Code's hook protocol; for this hook it is a
`hookSpecificOutput` object with `hookEventName: "PostToolUse"` and an `updatedToolOutput` that
replaces the Bash result. Print nothing on a pass: plain PostToolUse stdout is not read as output,
and a SubagentStop hook that prints on its pass path becomes a message the agent answers.

Name the module for what it does (`post_tool_use_secret_redact_guard.py`, `done_flip_guard.py`).
The canonical ONEX handler shape, `handle(request: ModelX) -> ModelY`, is for node handlers; hook
modules are scripts run by a shell wrapper and use a `main()` entry point as above.

## 2. Write the shell script

The core of the guard's script, after it has located its own directory and exited in lite mode:

```bash
PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "${SCRIPT_DIR}/../.." && pwd)}"
HOOKS_DIR="${PLUGIN_ROOT}/hooks"
HOOKS_LIB="${HOOKS_DIR}/lib"
source "${HOOKS_DIR}/scripts/common.sh"
GUARD="${HOOKS_LIB}/post_tool_use_secret_redact_guard.py"
if [[ ! -f "$GUARD" ]]; then
    exit 0
fi
TOOL_INFO=$(cat)
TOOL_NAME=$(echo "$TOOL_INFO" | jq -r '.tool_name // ""' 2>/dev/null) || TOOL_NAME=""
if [[ "$TOOL_NAME" != "Bash" ]]; then
    exit 0
fi
RESULT=$(printf '%s' "$TOOL_INFO" | "$PYTHON_CMD" "$GUARD" 2>>"${LOG_FILE:-/dev/null}") || {
    exit 0
}
if [[ -n "$RESULT" ]]; then
    printf '%s\n' "$RESULT"
fi
exit 0
```

What to keep in a new script:

- **Run Python as `"$PYTHON_CMD"`.** Sourcing `hooks/scripts/common.sh` sets it through
  `find_python()`, which tries `PLUGIN_PYTHON_BIN`, then `$CLAUDE_PLUGIN_DATA/.venv`, then the
  repository's `.venv`, then `$ONEX_REGISTRY_ROOT/omniclaude/.venv`, then
  `$OMNICLAUDE_PROJECT_ROOT/.venv`. Never call a bare `python`.
- **Respect lite mode** (`omniclaude_mode` from `plugins/onex/lib/mode.sh`), unless the hook is a security
  guard that must run everywhere.
- **Add a mask bit check for a hook that may be switched off.** `onex_hook_gate <NAME> || exit 0`
  (from `common.sh`) exits when the hook's bit is cleared in `ONEX_HOOKS_MASK`, for example
  `onex_hook_gate POST_TOOL_USE_QUALITY || exit 0` in `post-tool-use-quality.sh`. Bit names come
  from `hooks/lib/hook_bits.sh`, which is generated from omnibase_core (its header names the
  generator); do not edit it by hand. Security guards deliberately take no mask bit.
- **Write logs under `$ONEX_STATE_DIR`**, as the shipped scripts do
  (`$ONEX_STATE_DIR/hooks/logs/...`), not under `~/.claude/`.

## 3. Register it in hooks.json

Add an entry under the event. The guard's registration:

```json
"PostToolUse": [
  {
    "matcher": "Bash",
    "hooks": [
      {
        "type": "command",
        "command": "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/post_tool_use_secret_redact_guard.sh"
      }
    ]
  }
]
```

`matcher` is matched against the tool name; omit it to match every call. Order within an event is
behaviour and is checked by the inventory gate. A PreToolUse guard that refuses unsafe actions also
sets `"onFailure": "block"` on its hook entry, so that a guard which cannot start or times out
blocks the action instead of letting it through. Observers never set it.

## 4. Declare it in the hook inventory

Add an entry to `expected_hooks` in `plugins/onex/hooks/contracts/hook_inventory.yaml` with these
fields: `script`, `event`, `matcher`, `order`, `ticket`, `owner`, `purpose`, `enforcement`,
`on_failure` (`block` or `open`, with `on_failure_reason` where a refusing hook stays open),
`lite_mode_exit`, `mask` (`gate_call` and `bit_defined`) and `canary`. A hook that refuses or
rewrites (`enforcement: true`) needs a canary: a stdin payload and the exit code and output it must
produce. The guard's canary sends a Bash `tool_response` holding a fake API key and expects exit 0,
`updatedToolOutput` and `REDACTED` in stdout, and the key absent.

`scripts/validation/validate_hook_inventory.py` checks the inventory against `hooks.json` and the
scripts on disk, and runs as the `hook-inventory-gate` CI job. Its failures name the cause, for
example `UNDECLARED_REGISTRATION`, `MATCHER_MISMATCH`, `ORDER_MISMATCH` or
`ENFORCEMENT_WITHOUT_CANARY`. Run it locally before you push:

```bash
python scripts/validation/validate_hook_inventory.py
uv run pytest tests/hooks/test_hook_inventory.py -v
```

## 5. Choose the exit codes

- **Pass:** exit 0. A guard's pass path must exit 0; with `onFailure: block`, any exit code other
  than 0 or 2 blocks.
- **Refuse (PreToolUse guard):** exit 2 with the reason. The shipped guards also print a JSON
  object with `"decision": "block"`; see the done-flip guard's canary in the inventory.
- **Observer or advisory hook:** exit 0 on infrastructure failure (broker down, database down,
  malformed stdin) and degrade.
- **Bus records:** emit through `onex_emit_bounded` from `hooks/lib/emit_bounded.sh`, followed by
  `|| onex_emit_fail_exit "$INPUT"`. An emit that misses its budget (`ONEX_HOOK_EMIT_BUDGET_S`,
  default 30 seconds) exits 2 and blocks the action; never background or disown an emit. See
  [Emit Daemon Architecture](../architecture/emit-daemon-architecture.md).

## 6. Write a unit test

Hook tests live in `tests/hooks/` and `tests/unit/hooks/lib/`. `tests/conftest.py` inserts
`plugins/onex/hooks/lib` into `sys.path`, so a test imports a hook module by name. The guard's test
file, `tests/hooks/test_post_tool_use_secret_redact_guard.py`, imports `evaluate_and_redact` and
`build_redaction_output`, marks the module with `pytestmark = pytest.mark.unit`, tests the decision
function with realistic payloads (including output that must pass through untouched) and runs the
script once through `subprocess` to check the wire output. Run:

```bash
uv run pytest tests/hooks/test_post_tool_use_secret_redact_guard.py -v
uv run pytest tests/ -m unit
```

## 7. Load it and verify

Install the full plugin from the development marketplace in your checkout:

```bash
claude plugin marketplace add plugins/onex-dev-marketplace
claude plugin install onex@omninode-tools-dev
```

Then check what a session will actually load:

```bash
python3 plugins/onex/hooks/lib/plugin_deploy_readback.py
```

It resolves the load path the way Claude Code does, through the marketplace source chain, and lists
every registration with an `EXEC-OK` check. A `HOOK_SCRIPT_MISSING` or `MERGED_NOT_DEPLOYED`
tripwire means the session will not run what you merged. Then start a new Claude Code session: only a
new session is sure to have re-read `hooks.json`.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---------|--------------|------------|
| Handler never runs | Not registered, wrong matcher, or a stale load path | Check `hooks.json`, then run `plugin_deploy_readback.py` and start a new session |
| CI `hook-inventory-gate` fails | Registration not declared, or order or matcher differs | Run `validate_hook_inventory.py` and fix the inventory entry |
| Hook exits early with no effect | Lite mode, or its mask bit cleared | Check `omniclaude_mode`, and `ONEX_HOOKS_MASK` in the environment and in `~/.omnibase/.env` (a saved mask value leaves hooks added later switched off) |
| `ModuleNotFoundError` or the wrong interpreter | `find_python()` chose another venv | Set `PLUGIN_PYTHON_BIN` to the interpreter to use |
| Every tool call is blocked | A PreToolUse guard exits non-zero on its pass path | Make the pass path exit 0 |

## Reference

The synchronous budgets are `SessionStart` and `SessionEnd` under 50 ms, `PostToolUse` under
100 ms and `UserPromptSubmit` under 500 ms typical. The contributor rules for hooks are in
`CLAUDE.md` at the root of the `omniclaude` repository ("Failure Modes", "Performance Budgets" and
"Hook development").
