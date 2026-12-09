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
the plugin in the public `omniclaude` repository as its hooks configuration registers it.

## Two plugins

The `omniclaude` repository holds two Claude Code plugins:

- **The delegation plugin** (`plugins/onex-delegate`) is what `onex@omninode-tools` installs from
  the public marketplace. Its only hook is a `UserPromptSubmit` command that runs
  `onex delegation-hook` and sends the prompt to `onex` when delegation is on. That path is
  described in [Delegation Dispatch Architecture](delegation-dispatch.md) and the
  [Delegation quickstart](../guides/onex-plugin-quickstart.md); it is not part of the flow below.
- **The full plugin** (`plugins/onex`) carries the guards, recorders and bus mirrors described on
  this page. It is published only through the repository's development marketplace
  (`plugins/onex-dev-marketplace`, marketplace name `omninode-tools-dev`), for contributors.

The rest of this page is about the full plugin.

## How a prompt reaches the bus

When the user submits a prompt, Claude Code runs `user_prompt_submit_bus_mirror.sh` with the hook
input as JSON on stdin. The script:

1. Reads the session, agent, transcript, working-directory and turn fields from the input with
   `jq`, and builds a metadata payload that carries the prompt's length but never its text.
2. Appends that payload as a `prompt.submitted` event to the local hook journal by running
   `hooks/lib/hook_emit_append.py` through `onex_emit_bounded`.
3. Pipes the hook input to `hooks/lib/hook_content_capture.py --kind prompt`, which journals the
   prompt text as a `content.captured` record. Setting `OMNICLAUDE_CONTENT_CAPTURE` to `0`, `off`,
   `false` or `no` turns this capture off.
4. Pipes the hook input to `hooks/lib/hook_claude_capture.py`, which journals the `hook.event`
   lineage record (session, agent, turn and tool-use ids, plus the content fields of the input).
   `OMNICLAUDE_HOOK_CAPTURE` set to `0`, `off`, `false` or `no` turns it off.
5. Returns no `additionalContext`, so the registered prompt hook does not change what the model
   sees.

The other bus mirrors follow the same pattern: `session_start_bus_mirror.sh` appends
`session.started`, `post_tool_use_bus_mirror.sh` appends `tool.executed`,
`session_end_bus_mirror.sh` appends `session.ended`, and `stop_content_capture.sh` journals the
reply.

A separate, long-running drainer process, `hooks/lib/hook_emit_drainer.py`, publishes the backlog
through omnimarket's `HandlerEventEmitEffect` to the bus lane declared in
`plugins/onex/hooks/contracts/hook_edge_lane.yaml`. The journal and the drainer are described in
[Emit Daemon Architecture](emit-daemon-architecture.md). The event registry in omnimarket maps
each event type to its topics.

Every registration must also be declared in the typed inventory
`plugins/onex/hooks/contracts/hook_inventory.yaml`, and the `hook-inventory-gate` CI job fails on
any difference between the inventory, `hooks.json` and the scripts on disk.
[Adding a Hook Handler](../guides/adding-a-hook-handler.md) walks through the steps.

## Where it lives

- `omniclaude`: `plugins/onex/hooks/hooks.json` (the full plugin's registrations) and
  `plugins/onex/hooks/scripts/user_prompt_submit_bus_mirror.sh` (the registered prompt hook).
- `omnimarket`: `src/omnimarket/nodes/node_emit_daemon/registries/topics.yaml` (event type to
  topic mapping).

## Current limits

- In `omniclaude`, the prompt text travels raw in the `content.captured` and `hook.event` records,
  which omnimarket's event registry publishes with the `passthrough` transform, so neither record
  is scrubbed or hashed.
- In `omniclaude`, the capture contract's `payload_encryption` setting, which seals both payloads
  when a key is configured, is off by default.
- In `omniclaude`, each journal append runs in the foreground with a time budget
  (`ONEX_HOOK_EMIT_BUDGET_S`, default 30 seconds), and an append that misses it or fails blocks the
  prompt.
- In `omniclaude`, the prompt pipeline in `plugins/onex/hooks/scripts/user-prompt-submit.sh`, the
  only caller of the [context enrichment](context-enrichment-pipeline.md) runner, is still in the
  repository, but nothing registers it and no script runs it.
