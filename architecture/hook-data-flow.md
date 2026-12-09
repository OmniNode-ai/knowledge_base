---
type: architecture
status: accepted
date: "2026-06-24"
title: "Hook Data Flow Architecture"
topics: ["omniclaude", "hooks", "data-flow"]
refs: []
---

# Hook Data Flow Architecture

This page follows the data that a Claude Code hook event produces in the OmniNode plugin, from the
moment Claude Code runs a hook script to the moment the event reaches the event bus. It describes
the plugin in the public `omniclaude` repository as its hooks configuration registers it, and ends
with the prompt pipeline that is in the repository but not registered.

## Two plugins, two sets of hooks

The `omniclaude` repository holds two Claude Code plugins:

- **The delegation plugin** (`plugins/onex-delegate`) is what `onex@omninode-tools` installs from
  the public marketplace. Its only hook is a `UserPromptSubmit` command that runs
  `onex delegation-hook` with a 300-second timeout and sends the prompt to `onex` when delegation is
  on. That path is described in
  [Delegation Dispatch Architecture](delegation-dispatch.md) and the
  [Delegation quickstart](../guides/onex-plugin-quickstart.md); it is not part of the flow below.
- **The full plugin** (`plugins/onex`) carries the guards, recorders and bus mirrors described on
  this page. It is published only through the repository's development marketplace
  (`plugins/onex-dev-marketplace`, marketplace name `omninode-tools-dev`), for contributors.

The rest of this page is about the full plugin.

## What is registered

`plugins/onex/hooks/hooks.json` is the single registration surface. The registrations that do work
of their own are:

| Event | Scripts | Kind |
|-------|---------|------|
| `PreToolUse` | `pre_tool_use_done_flip_guard.sh`, `pre_tool_use_ticket_creation_gate.sh`, `pre_tool_use_bash_guards.sh`, `pre_tool_use_agent_model_guard.sh`, `pre_tool_use_lane_liveness_guard.sh`, `pre_tool_use_overseer_foreground_block.sh`, `pre_tool_use_actor_line_guard.sh` | Guards, each with `"onFailure": "block"` and a tool-name matcher |
| `PreToolUse` | `pre_tool_use_lane_open.sh`, `pre_tool_use_skill_started.sh` | Recorders |
| `PostToolUse` | `post_tool_use_secret_redact_guard.sh` (matcher `Bash`), `post_tool_use_bus_mirror.sh`, `post-tool-use-quality.sh` (matcher `Skill`) and five other hooks | Redaction and recording |
| `SubagentStop` | `subagent_stop_secret_leak_guard.sh`, `subagent_stop_report_contract_guard.sh`, `subagent_stop_lane_termination_guard.sh` | Guards that run when a subagent ends |
| `Stop` | `stop_content_capture.sh` | Records the assistant reply |
| `SessionStart` / `SessionEnd` | `session_start_bus_mirror.sh` and three other start scripts; `session_end_bus_mirror.sh` | Session records |
| `UserPromptSubmit` | `user_prompt_submit_bus_mirror.sh` | Prompt record (below) |

`claude_hook_capture.sh` is registered on almost every event as well, including all the events not
listed above (`Notification`, `PreCompact`, `PostCompact`, `PermissionRequest`, `TaskCompleted` and
so on). It writes one lineage record per hook call.

Every registration must also be declared in the typed inventory
`plugins/onex/hooks/contracts/hook_inventory.yaml`, with an owner, a purpose, its failure posture and,
for a hook that can refuse, a canary. The `hook-inventory-gate` CI job
(`scripts/validation/validate_hook_inventory.py`) fails on any difference between the inventory,
`hooks.json` and the scripts on disk. The inventory also lists the scripts that are deliberately
disabled or unregistered, with the reason for each. [Adding a Hook Handler](../guides/adding-a-hook-handler.md)
walks through the steps.

## One prompt, step by step

When the user submits a prompt, Claude Code runs `user_prompt_submit_bus_mirror.sh` with the hook
input as JSON on stdin. The script:

1. Exits 0 at once, reading and discarding stdin, when the plugin runs in lite mode or when the
   working directory is not an OmniNode repository (unless `ONEX_LANE` is set). The script also
   calls `onex_hook_gate USER_PROMPT_SUBMIT`, but `hooks/lib/hook_bits.sh` defines no bit of that
   name, so the gate never closes and `ONEX_HOOKS_MASK` cannot switch this hook off.
2. Reads `session_id` (or `sessionId`), `agent_id`, `transcript_path`, `cwd` and `turn_id` from the
   input with `jq`, and builds a metadata payload that carries the prompt's length but never its text:

   ```json
   {"session_id": "...", "working_directory": "<basename of cwd>", "prompt_length": 42, "hook_source": "user_prompt_submit"}
   ```

3. Appends that payload as a `prompt.submitted` event to the local hook journal by running
   `hooks/lib/hook_emit_append.py` through `onex_emit_bounded` (see below). The appender drops an
   event that the plugin's declared developer admission policy excludes; a refusal drops the event
   and never blocks the prompt.
4. Pipes the hook input to `hooks/lib/hook_content_capture.py --kind prompt`, which journals the
   prompt text as a `content.captured` record. The text is captured raw. Setting
   `OMNICLAUDE_CONTENT_CAPTURE` to `0`, `off`, `false` or `no` turns this capture off, and it also
   journals nothing when the local drainer does not list the event type or when its contract
   resolver cannot be loaded.
5. Pipes the hook input to `hooks/lib/hook_claude_capture.py`, which journals the `hook.event`
   lineage record (session, agent, turn and tool-use ids, plus the content fields of the input).
   For this one event the lineage capture runs here rather than from `claude_hook_capture.sh`, so
   that it reads the turn id the metadata append has just opened. `OMNICLAUDE_HOOK_CAPTURE` set to
   `0`, `off`, `false` or `no` turns it off.
6. Prints nothing on stdout except a notice the emit step may have written. It never returns
   `additionalContext`, so the registered prompt hook does not change what the model sees.

Each append runs in the foreground through `onex_emit_bounded` (`hooks/lib/emit_bounded.sh`), which
starts `hooks/lib/hook_emit_bounded.py` with its own process group and a time budget
(`ONEX_HOOK_EMIT_BUDGET_S`, default 30 seconds). If an append misses the budget or fails, the
script calls `onex_emit_fail_exit`, which exits 2. For `UserPromptSubmit` that blocks the prompt and
shows the cause; a Stop hook that is already re-running because of an earlier block exits 1 instead.

The other bus mirrors follow the same pattern: `session_start_bus_mirror.sh` appends
`session.started`, `post_tool_use_bus_mirror.sh` appends `tool.executed` (and, through
`hook_content_capture.py --kind tool`, the tool input and result), `session_end_bus_mirror.sh`
appends `session.ended`, and `stop_content_capture.sh` journals the reply with `--kind stop`.

## From the journal to the bus

The hook process never talks to Kafka. `hook_emit_append.py` is written to use only the standard
library and writes one record to `$ONEX_STATE_DIR/hook_emit_journal` (or
`~/.onex_state/hook_emit_journal`).
A separate, long-running drainer process, `hooks/lib/hook_emit_drainer.py`, publishes the backlog
through omnimarket's `HandlerEventEmitEffect` to the bus lane declared in
`plugins/onex/hooks/contracts/hook_edge_lane.yaml`. The journal, the drainer and the older socket
client are described in [Emit Daemon Architecture](emit-daemon-architecture.md).

The event registry in omnimarket (`src/omnimarket/nodes/node_emit_daemon/registries/topics.yaml`)
maps each event type to its topics. For a prompt:

| Event type | Topic | Transform |
|------------|-------|-----------|
| `prompt.submitted` | `onex.evt.omniclaude.prompt-submitted.v1` | `redact_capture` |
| `prompt.submitted` | `onex.cmd.omniintelligence.claude-hook-event.v1` | none named |
| `content.captured` | `onex.cmd.omniintelligence.content-captured.v1` | `passthrough` |
| `hook.event` | `onex.evt.omniclaude.hook-event.v1` | `passthrough` |

The `prompt.submitted` record carries no prompt text, and its `onex.evt.*` half passes through the
`redact_capture` transform, which applies the capture-redaction contract
`src/omnimarket/nodes/node_event_emit_effect/contracts/capture_redaction.yaml` (any field the
contract does not name is replaced by a hash). The prompt text itself travels in the other two
records, as the harness sent it: `content.captured` on the command topic, and `hook.event`, which
carries every content field of the hook input, on `onex.evt.omniclaude.hook-event.v1`. Neither
record is scrubbed or hashed. The capture contract
`src/omniclaude/hooks/contracts/contract_hook_claude_capture.yaml` has a `payload_encryption`
setting, off by default, that seals both payloads when a key is configured.

## Failure behaviour

| Failure | What happens |
|---------|--------------|
| Lite mode or a non-OmniNode directory | The script exits 0 and records nothing |
| `jq` missing | The script exits 0 and records nothing |
| A journal append misses its budget or fails | The script exits 2 and the prompt is blocked with the cause on stderr |
| Content or lineage capture turned off or not possible | No `content.captured` or `hook.event` record; the metadata record is still written |
| Broker unreachable | Records stay in the journal; the drainer backs off and retries (see the emit page) |
| Drainer not running | Records accumulate in the journal up to its bound |

## The unregistered prompt pipeline

`plugins/onex/hooks/scripts/user-prompt-submit.sh` is still in the repository, but the inventory
lists it as dormant: nothing registers it and no script runs it. The same is true of
`session-start.sh` and `session-end.sh`. In a standard install none of the steps below run.

Read as code, the script runs these steps in order:

1. Automated-workflow detection with `hooks/lib/agent_detector.py`.
2. Agent routing with `hooks/lib/route_via_events_wrapper.py`.
3. Pattern injection with `hooks/lib/context_injection_wrapper.py`.
4. Pending pattern advisories with `hooks/lib/pattern_advisory_formatter.py load`.
5. Intent classification with `hooks/lib/intent_classifier.py`.
6. A poll of the delegation socket for finished background jobs from earlier prompts.
7. Context enrichment with `hooks/lib/context_enrichment_runner.py`, only when both
   `ENABLE_LOCAL_INFERENCE_PIPELINE` and `ENABLE_LOCAL_ENRICHMENT` are `true`; see
   [Context Enrichment Pipeline Architecture](context-enrichment-pipeline.md).
8. On the first prompt of a session that names a ticket key, ticket context with
   `hooks/lib/ticket_context_injector.py`, unless `OMNICLAUDE_TICKET_INJECTION_ENABLED` is false.

The routing, pattern, advisory, intent and enrichment steps run through a `run_with_timeout`
helper in the script, so a slow step is cut off rather than awaited.

Its output is a `hookSpecificOutput.additionalContext` block assembled from those steps. All of
these modules remain on disk, so registering the script again would be a configuration change plus
an inventory declaration.

## Key files

All paths are in the `omniclaude` repository unless another repository is named.

| File | Role |
|------|------|
| `plugins/onex/hooks/hooks.json` | Registrations for the full plugin |
| `plugins/onex/hooks/contracts/hook_inventory.yaml` | Typed inventory checked by `hook-inventory-gate` |
| `plugins/onex/hooks/scripts/user_prompt_submit_bus_mirror.sh` | The registered prompt hook |
| `plugins/onex/hooks/scripts/claude_hook_capture.sh` | Lineage capture on every other event |
| `plugins/onex/hooks/lib/emit_bounded.sh`, `hook_emit_bounded.py` | Foreground, time-bounded emit |
| `plugins/onex/hooks/lib/hook_emit_append.py` | Journal append |
| `plugins/onex/hooks/lib/hook_content_capture.py` | Prompt, tool and reply content records |
| `plugins/onex-delegate/hooks/hooks.json` | The delegation plugin's single prompt hook |
| omnimarket `src/omnimarket/nodes/node_emit_daemon/registries/topics.yaml` | Event type to topic mapping |
