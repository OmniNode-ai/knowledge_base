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

```
hook script
  └─ onex_emit_bounded <label> "$PYTHON_CMD" hooks/lib/hook_emit_append.py --event-type ... --payload ...
        │  foreground, own process group, budget ONEX_HOOK_EMIT_BUDGET_S (default 30 s)
        ▼
  $ONEX_STATE_DIR/hook_emit_journal/        (default ~/.onex_state/hook_emit_journal)
        │  one file per record, bounded at 50,000 records
        ▼
  hooks/lib/hook_emit_drainer.py            (one resident process, supervised by launchd or systemd)
        │  omnimarket HandlerEventEmitEffect: topic fan-out, enrichment, partition keys
        ▼
  the bus lane declared in plugins/onex/hooks/contracts/hook_edge_lane.yaml
```

**Append.** `hook_emit_append.py` and `hook_emit_journal.py` are written to use only the Python
standard library, so an append loads no heavy packages and makes no network call. The reason is
cost: the publishing handler pulls in a large dependency chain on import, and paying that once per
tool call is what the split avoids. The appender drops an event that the plugin's declared
developer admission policy excludes.

**Bounded, foreground emits.** Hook scripts run the append through `onex_emit_bounded`
(`hooks/lib/emit_bounded.sh`, which calls `hooks/lib/hook_emit_bounded.py`). It gives the append
its own process group and a time budget, kills the whole group on a miss, prints the cause on
stderr, raises one operator alarm per failure episode and returns 2. The script then calls
`onex_emit_fail_exit`, which exits 2, so the tool call or prompt is blocked and the cause is shown.
There is no spool and no fail-open branch on this step. `SessionEnd` is the one detached emit,
because Claude Code ignores that hook's exit code.

**The journal bound.** The journal holds a bounded number of records (`DEFAULT_MAX_RECORDS` in
`hook_emit_journal.py`, 50,000 at the time of writing). When it is full the oldest records are
dropped, except work-ledger rows, which the drop passes over. Each drop is written to a
`hook_emit_journal_losses.jsonl` file beside the journal directory.

**The drainer.** `hook_emit_drainer.py` is a plain script whose lifecycle belongs to the operating
system: `scripts/launchd/ai.omninode.hook-emit-drainer.plist` (KeepAlive) on macOS and
`scripts/systemd/ai.omninode.hook-emit-drainer.service` on Linux, installed by
`scripts/install-hook-emit-drainer.sh`. The installer is a manual step: nothing in the plugin
starts the drainer, and a session start prints an alarm when the journal holds records and the
service definition is missing. A lock keeps the drainer a singleton. It:

- polls the journal in cycles and publishes a batch of records per cycle through omnimarket's
  `HandlerEventEmitEffect` (`node_event_emit_effect`);
- reuses one bus connection across records (`hooks/lib/hook_emit_bus.py`, `PersistentBus`), and
  discards it after any failure;
- deletes a record only after a confirmed publish, so delivery is at least once: a drainer killed
  mid-publish replays the record on restart;
- backs off after a failed cycle. A record at the head of the journal that has failed five times in
  a row is moved to a `quarantine` directory, but only when a record behind it publishes, so a broker
  outage quarantines nothing;
- exits with code 75, so that its supervisor restarts it, when the capture-redaction contract, the
  event registry or the omnimarket version changes on disk;
- takes the broker address and transport settings from `hook_edge_lane.yaml` before its first
  publish. `scripts/validation/validate_hook_edge_lane.py` is a merge gate that checks the drainer
  and the bus-mirror scripts against that contract.

**Health.** `hooks/lib/hook_emit_health.py` reads two facts off this path: the backlog depth of the
journal and the drainer's status file, which records its last cycle and its last confirmed
publish. A running drainer that cannot publish shows a rising backlog with a frozen last-publish
time; a dead drainer shows a frozen last-cycle time. The check prints a JSON verdict, exits 1 when
it alerts, and alerts only while records are queued, so a machine with an empty journal and no
drainer is not reported.

## Path 2: the socket client and `node_emit_daemon`

`plugins/onex/hooks/lib/emit_client_wrapper.py` is the client. Its public functions are
`emit_event(event_type, payload)`, `daemon_available()`, `get_status()` and `reset_client()`.
Callers include `route_via_events_wrapper.py`, `pattern_enforcement.py`,
`enrichment_observability_emitter.py` and `metrics_emitter.py`.

`emit_event()`:

1. Rejects an event type that is not in `SUPPORTED_EVENT_TYPES` (a frozenset in the same file),
   logging a warning and returning `False`.
2. Adds `task_id` from `ONEX_TASK_ID` and `session_id` from `CLAUDE_CODE_SESSION_ID` when the
   payload lacks them.
3. Opens a fresh connection to the socket for each event (`_SocketEmitClient`). Inside a running
   asyncio loop the blocking call runs on a one-thread executor.
4. Returns `True` when the daemon answers `queued`. That means the daemon accepted the event, not
   that the broker did.

It never raises for an infrastructure failure and has no journal fallback: when no daemon listens,
the event is dropped and `emit_event()` returns `False`.

The client's socket path is `~/.claude/emit.sock`, overridden by `OMNICLAUDE_EMIT_SOCKET`; its
timeout is 5.0 seconds, overridden by `OMNICLAUDE_EMIT_TIMEOUT`. The full plugin does not start a
daemon: `hooks/scripts/common.sh` records that nothing in the plugin opens `~/.claude/emit.sock`.
An `emit_event()` caller therefore reaches a daemon only on a machine where one has been started on
that path.

### The protocol

Newline-delimited JSON over a Unix `SOCK_STREAM` socket, one request and one response per
connection. The client refuses a response larger than 1 MB.

```text
Request:  {"event_type": "...", "payload": {...}}\n
Response: {"status": "queued", "event_id": "..."}\n
Ping:     {"command": "ping"}\n
Pong:     {"status": "ok", "queue_size": N, "spool_size": N}\n
```

### The daemon

The daemon is `src/omnimarket/nodes/node_emit_daemon` in omnimarket ("Portable event publishing
daemon with pluggable registry and Kafka publisher"). It runs as a module:

```bash
python -m omnimarket.nodes.node_emit_daemon start --kafka-bootstrap-servers <host:port>
python -m omnimarket.nodes.node_emit_daemon health
python -m omnimarket.nodes.node_emit_daemon stop
```

`start` also takes `--socket-path`, `--pid-path`, `--spool-dir`, `--event-registry` and log
options. Without `--socket-path` the socket is `ONEX_EMIT_SOCKET_PATH`, else
`$XDG_RUNTIME_DIR/onex/emit.sock`, else a path from omnimarket's runtime-path settings. This
default differs from the client's `~/.claude/emit.sock`, so point the two at the same path
(`--socket-path` or `ONEX_EMIT_SOCKET_PATH` on the daemon, `OMNICLAUDE_EMIT_SOCKET` on the client).

Its settings are `ModelEmitDaemonConfig` (`models/model_emit_daemon_config.py`). Its defaults are
bounded: a memory queue of 100 events, a disk spool of up to 1,000 events or 10 MiB (`spool_dir`,
`ONEX_EMIT_SPOOL_DIR`), 1 MiB per payload, 3 publish attempts with backoff, and a circuit breaker
that opens after 5 consecutive failures.

How the daemon keeps an event while the broker is down depends on the topic's durability tier,
which `registries/topics.yaml` declares for every topic (`telemetry` or `duty_critical`). The
topics named on this page are all `telemetry`: the daemon holds them in the bounded memory queue,
spools to disk up to the spool limits and drops the oldest on overflow. `duty_critical` topics go
to an append-only durable outbox instead.

## The event registry and redaction

`registries/topics.yaml` in `node_emit_daemon` is the one registry. For each event type it lists
the topics to write (its fan-out), the payload transform for each topic, the partition key field
and the required fields. One event can fan out to several topics; `prompt.submitted`, for example,
goes to `onex.evt.omniclaude.prompt-submitted.v1` and to
`onex.cmd.omniintelligence.claude-hook-event.v1`. omniclaude's own registry (`src/omniclaude/hooks/event_registry.py`)
and topic enum (`TopicBase` in `src/omniclaude/hooks/topics.py`) are projections of this file, and
a drift validator in omnimarket (`omnimarket.validators.event_registry_drift`) fails CI when they
disagree.

Redaction for topics that use the `redact_capture` transform is the YAML contract
`src/omnimarket/nodes/node_event_emit_effect/contracts/capture_redaction.yaml`; `redaction.py`
holds no field names or secret patterns of its own. Each field is assigned a class:
`capture_verbatim`, `capture_hashed`, `capture_shape_only`, `capture_scrubbed` (secret-shaped spans
replaced in place) or `never_capture`, and a field the contract does not name falls to `capture_hashed`. Content records
(`content.captured`, `hook.event`) use the `passthrough` transform and are not redacted; see
[Hook Data Flow Architecture](hook-data-flow.md).

## Failure modes

| Failure | Journal path | Socket path |
|---------|--------------|-------------|
| Append misses its budget or fails | Hook exits 2; the action is blocked and the cause shown | — |
| No daemon listening | — | `emit_event()` logs a warning and returns `False`; event dropped |
| Socket timeout or broken pipe | — | Same as above |
| Unknown event type | Drainer cannot resolve it; the record holds the journal head until it is quarantined | Rejected before connecting; returns `False` |
| Broker unreachable | Records stay queued; the drainer backs off | For telemetry topics the daemon queues, spools to disk, then opens its circuit breaker |
| Drainer not running | Backlog grows to the journal bound, then the oldest records drop and are logged | — |

## Diagnostic commands

Run from an `omniclaude` checkout:

```bash
# Journal path: backlog depth and drainer state
python plugins/onex/hooks/lib/hook_emit_health.py

# Socket path: is a daemon listening on the client's socket?
python plugins/onex/hooks/lib/emit_client_wrapper.py ping
python plugins/onex/hooks/lib/emit_client_wrapper.py status --json
python plugins/onex/hooks/lib/emit_client_wrapper.py emit \
    --event-type session.started --payload '{"session_id": "test-123"}'
```

## Key files

| File | Role |
|------|------|
| omniclaude `plugins/onex/hooks/lib/hook_emit_append.py`, `hook_emit_journal.py` | Journal append and bound |
| omniclaude `plugins/onex/hooks/lib/emit_bounded.sh`, `hook_emit_bounded.py` | Foreground, time-bounded emit |
| omniclaude `plugins/onex/hooks/lib/hook_emit_drainer.py`, `hook_emit_bus.py` | Drainer and its reused bus connection |
| omniclaude `plugins/onex/hooks/lib/hook_emit_health.py` | Journal-path health |
| omniclaude `plugins/onex/hooks/contracts/hook_edge_lane.yaml` | The bus lane hooks publish to |
| omniclaude `plugins/onex/hooks/lib/emit_client_wrapper.py` | Socket client (`emit_event`) |
| omnimarket `src/omnimarket/nodes/node_emit_daemon/` | The emit daemon and `registries/topics.yaml` |
| omnimarket `src/omnimarket/nodes/node_event_emit_effect/` | `HandlerEventEmitEffect` and `contracts/capture_redaction.yaml` |

Related: [OmniMarket Event Registry](omnimarket-event-registry.md).
