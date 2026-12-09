---
type: architecture
status: accepted
date: "2026-06-24"
title: "Emit Daemon Architecture"
topics: ["omniclaude", "emit-daemon", "kafka"]
refs: []
---

# Emit Daemon Architecture

Hooks in the OmniNode Claude Code plugin (`plugins/onex` in the public `omniclaude` repository)
record what happens in a session as events on the event bus. A hook must not wait on a broker, so
events leave a hook process through one of two local hand-offs:

- **The hook journal and its drainer.** Every registered bus-mirror and capture hook uses this
  path. The hook appends a record to a directory on local disk; one long-running drainer process
  publishes the backlog.
- **The emit socket client and the emit daemon.** Library code in `plugins/onex/hooks/lib/`
  calls `emit_event()`, which sends the event over a Unix domain socket to the emit daemon, an
  omnimarket node (`node_emit_daemon`) that queues and publishes it.

Both paths resolve event types to topics through the same registry,
`src/omnimarket/nodes/node_emit_daemon/registries/topics.yaml` in omnimarket. For where hook events
come from, see [Hook Data Flow Architecture](hook-data-flow.md).

## Path 1: the hook journal and the drainer

1. A hook script runs `hooks/lib/hook_emit_append.py` through `onex_emit_bounded`
   (`hooks/lib/emit_bounded.sh`), which gives the append its own process group and a time budget
   and returns 2 on a miss. The script then exits 2, so the tool call or prompt is blocked and the
   cause is shown. `SessionEnd` is the one detached emit, because Claude Code ignores that hook's
   exit code.
2. The append writes one file per record to the journal directory.
3. The drainer, `hooks/lib/hook_emit_drainer.py`, runs as one resident process supervised by
   launchd (macOS) or systemd (Linux), installed by `scripts/install-hook-emit-drainer.sh`. It takes
   the broker address and transport settings from `plugins/onex/hooks/contracts/hook_edge_lane.yaml`
   and publishes the records through omnimarket's `HandlerEventEmitEffect`.
4. The drainer deletes a record only after a confirmed publish.

`hooks/lib/hook_emit_health.py` reads the backlog depth of the journal and the drainer's status
file.

## Path 2: the socket client and `node_emit_daemon`

`plugins/onex/hooks/lib/emit_client_wrapper.py` is the client. `emit_event(event_type, payload)`
rejects an event type that is not in its `SUPPORTED_EVENT_TYPES`, opens a fresh connection to the
socket for each event, and returns `True` when the daemon answers `queued`. That means the daemon
accepted the event, not that the broker did. It never raises for an infrastructure failure.

The client's socket path is `~/.claude/emit.sock`, overridden by `OMNICLAUDE_EMIT_SOCKET`. The
protocol is newline-delimited JSON over a Unix socket, one request and one response per
connection:

```text
Request:  {"event_type": "...", "payload": {...}}\n
Response: {"status": "queued", "event_id": "..."}\n
```

The daemon is `src/omnimarket/nodes/node_emit_daemon` in omnimarket. It runs as a module:

```bash
python -m omnimarket.nodes.node_emit_daemon start --kafka-bootstrap-servers <host:port>
python -m omnimarket.nodes.node_emit_daemon health
python -m omnimarket.nodes.node_emit_daemon stop
```

Without `--socket-path` the daemon's socket is `ONEX_EMIT_SOCKET_PATH`, else
`$XDG_RUNTIME_DIR/onex/emit.sock`, else a path from omnimarket's runtime-path settings.

From an `omniclaude` checkout, check each path with:

```bash
# Journal path: backlog depth and drainer state
python plugins/onex/hooks/lib/hook_emit_health.py

# Socket path: is a daemon listening on the client's socket?
python plugins/onex/hooks/lib/emit_client_wrapper.py ping
```

## Where it lives

- `omniclaude`: `plugins/onex/hooks/lib/hook_emit_drainer.py` (the drainer) and
  `plugins/onex/hooks/lib/emit_client_wrapper.py` (the socket client).
- `omnimarket`: `src/omnimarket/nodes/node_emit_daemon/` (the emit daemon and its
  `registries/topics.yaml`).

Related: [OmniMarket Event Registry](omnimarket-event-registry.md).

## Current limits

- In `omniclaude`, the full plugin starts no emit daemon, so an `emit_event()` caller reaches a
  daemon only on a machine where one has been started on the client's socket path.
- In `omniclaude`, `emit_event()` has no journal fallback: when no daemon listens, the event is
  dropped and `emit_event()` returns `False`.
- In `omnimarket`, the daemon's default socket path differs from the client's
  `~/.claude/emit.sock`, so the two must be pointed at the same path.
- In `omniclaude`, the drainer delivers at least once: a drainer killed mid-publish replays the
  record on restart.
